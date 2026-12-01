from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from papers import citations
from papers.models import Paper

from . import events
from .access import get_membership, require_editor, require_owner
from .forms import AddPaperForm, CommentForm, InviteForm, ProjectForm, RoleForm, TaskForm
from .models import Comment, Membership, Notification, Project, ProjectPaper, Task


def _safe_next(request, fallback):
    target = request.POST.get('next') or request.GET.get('next')
    if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
        return target
    return fallback


def _name(user):
    return user.profile.display_name if hasattr(user, 'profile') else user.username


# --- Projects ---------------------------------------------------------------

@login_required
def project_list(request):
    memberships = (
        Membership.objects.filter(user=request.user)
        .select_related('project', 'project__owner__profile')
        .annotate(
            paper_count=Count('project__project_papers', distinct=True),
            member_count=Count('project__memberships', distinct=True),
            open_tasks=Count('project__tasks', filter=~Q(project__tasks__status=Task.DONE), distinct=True),
        )
        .order_by('-project__created_at')
    )
    return render(request, 'projects/list.html', {'memberships': memberships})


@login_required
def project_create(request):
    form = ProjectForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            Membership.objects.create(project=project, user=request.user, role=Membership.OWNER)
            events.log(project, request.user, 'created the project', project.get_absolute_url())
        messages.success(request, 'Project created. Invite your team from the Members tab.')
        return redirect('project_detail', project_id=project.id)
    return render(request, 'projects/form.html', {'form': form, 'is_new': True})


@login_required
def project_detail(request, project_id):
    membership = get_membership(request, project_id)
    project = membership.project
    links = (
        project.project_papers.select_related('paper', 'added_by__profile')
        .annotate(comment_count=Count('paper__comments', filter=Q(paper__comments__project=project)))
        .prefetch_related('paper__tags')
    )
    task_counts = {row['status']: row['total'] for row in project.tasks.values('status').annotate(total=Count('id'))}
    context = {
        'project': project,
        'membership': membership,
        'tab': 'overview',
        'links': links,
        'add_form': AddPaperForm(user=request.user, project=project) if membership.can_edit else None,
        'task_summary': [(label, key, task_counts.get(key, 0)) for key, label in Task.STATUS],
        'activities': project.activities.select_related('actor__profile')[:12],
        'members': project.memberships.select_related('user__profile'),
        'recent_comments': project.comments.filter(paper__project_links__project=project)
        .select_related('author__profile', 'paper')
        .order_by('-created_at')[:5],
    }
    return render(request, 'projects/detail.html', context)


@login_required
def project_edit(request, project_id):
    membership = get_membership(request, project_id)
    require_owner(membership)
    form = ProjectForm(request.POST or None, instance=membership.project)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Project updated.')
        return redirect('project_detail', project_id=project_id)
    return render(request, 'projects/form.html', {'form': form, 'project': membership.project, 'is_new': False})


@login_required
def project_delete(request, project_id):
    membership = get_membership(request, project_id)
    require_owner(membership)
    project = membership.project
    if request.method == 'POST':
        project.delete()
        messages.success(request, f'Project "{project.title}" deleted.')
        return redirect('project_list')
    return render(
        request,
        'confirm_delete.html',
        {
            'object_label': f'the project "{project.title}"',
            'warning': 'All comments, tasks and activity in it will be deleted. Papers stay in their owners\' libraries.',
            'cancel_url': project.get_absolute_url(),
        },
    )


@login_required
def project_export(request, project_id):
    membership = get_membership(request, project_id)
    papers = Paper.objects.filter(project_links__project=membership.project).order_by('title')
    style = 'apa' if request.GET.get('style') == 'apa' else 'bibtex'
    response = HttpResponse(citations.export(papers, style), content_type='text/plain; charset=utf-8')
    name = slugify(membership.project.title)[:60] or 'project'
    response['Content-Disposition'] = f'attachment; filename="{name}.{"txt" if style == "apa" else "bib"}"'
    return response


# --- Members ----------------------------------------------------------------

@login_required
def invite_member(request, project_id):
    """Members tab. Everyone sees the list; only the owner gets the invite form."""
    membership = get_membership(request, project_id)
    project = membership.project
    form = None
    if membership.is_owner:
        form = InviteForm(request.POST or None, project=project)
        if request.method == 'POST' and form.is_valid():
            role = form.cleaned_data['role']
            invitee = form.invitee
            Membership.objects.create(project=project, user=invitee, role=role)
            events.log(project, request.user, f'added {_name(invitee)} as {role}', reverse('invite_member', args=[project.pk]))
            events.notify(
                invitee,
                f'{_name(request.user)} added you to "{project.title}" as {role}.',
                project.get_absolute_url(),
                actor=request.user,
            )
            messages.success(request, f'{invitee.username} joined the project as {role}.')
            return redirect('invite_member', project_id=project.pk)
    elif request.method == 'POST':
        raise PermissionDenied('Only the project owner can invite members.')
    members = project.memberships.select_related('user__profile').annotate(
        open_tasks=Count('user__assigned_tasks', filter=Q(user__assigned_tasks__project=project) & ~Q(user__assigned_tasks__status=Task.DONE))
    )
    return render(
        request,
        'projects/members.html',
        {'project': project, 'membership': membership, 'tab': 'members', 'form': form, 'members': members, 'role_form': RoleForm()},
    )


@login_required
@require_POST
def member_role(request, project_id, member_id):
    membership = get_membership(request, project_id)
    require_owner(membership)
    target = get_object_or_404(Membership, pk=member_id, project_id=project_id)
    form = RoleForm(request.POST)
    if target.is_owner or not form.is_valid():
        messages.error(request, 'That role change is not allowed.')
    else:
        target.role = form.cleaned_data['role']
        target.save(update_fields=['role'])
        events.log(membership.project, request.user, f'changed {_name(target.user)} to {target.role}')
        events.notify(target.user, f'Your role in "{membership.project.title}" is now {target.role}.', membership.project.get_absolute_url(), actor=request.user)
        messages.success(request, f'{target.user.username} is now a {target.role}.')
    return redirect('invite_member', project_id=project_id)


@login_required
@require_POST
def member_remove(request, project_id, member_id):
    membership = get_membership(request, project_id)
    require_owner(membership)
    target = get_object_or_404(Membership, pk=member_id, project_id=project_id)
    if target.is_owner:
        messages.error(request, 'The owner cannot be removed.')
    else:
        target.delete()
        events.log(membership.project, request.user, f'removed {_name(target.user)}')
        messages.success(request, f'{target.user.username} was removed from the project.')
    return redirect('invite_member', project_id=project_id)


@login_required
@require_POST
def project_leave(request, project_id):
    membership = get_membership(request, project_id)
    if membership.is_owner:
        messages.error(request, 'Owners cannot leave their own project. Delete it instead.')
        return redirect('project_detail', project_id=project_id)
    project = membership.project
    membership.delete()
    events.log(project, request.user, 'left the project')
    messages.success(request, f'You left "{project.title}".')
    return redirect('project_list')


# --- Papers inside a project -----------------------------------------------

@login_required
@require_POST
def project_add_paper(request, project_id):
    membership = get_membership(request, project_id)
    require_editor(membership)
    project = membership.project
    form = AddPaperForm(request.POST, user=request.user, project=project)
    fallback = project.get_absolute_url()
    if not form.is_valid():
        messages.error(request, 'Choose one of your own papers that is not in this project yet.')
        return redirect(_safe_next(request, fallback))
    paper = form.cleaned_data['paper']
    ProjectPaper.objects.create(project=project, paper=paper, added_by=request.user)
    url = reverse('project_paper', args=[project.pk, paper.pk])
    events.log(project, request.user, f'shared the paper "{paper.title}"', url)
    for m in project.memberships.select_related('user'):
        events.notify(m.user, f'{_name(request.user)} shared "{paper.title}" in {project.title}.', url, actor=request.user)
    messages.success(request, f'"{paper.title}" is now shared with {project.title}.')
    return redirect(_safe_next(request, fallback))


@login_required
@require_POST
def share_paper(request):
    """Share a paper from its detail page; the project is chosen in a dropdown."""
    project_id = request.POST.get('project', '')
    if not project_id.isdigit():
        messages.error(request, 'Choose a project to share into.')
        return redirect(_safe_next(request, reverse('paper_list')))
    return project_add_paper(request, int(project_id))


@login_required
@require_POST
def project_remove_paper(request, project_id, paper_id):
    membership = get_membership(request, project_id)
    link = get_object_or_404(ProjectPaper, project_id=project_id, paper_id=paper_id)
    if not (membership.is_owner or (membership.can_edit and link.added_by_id == request.user.id)):
        raise PermissionDenied('Only the owner or the person who shared it can remove this paper.')
    title = link.paper.title
    link.delete()
    events.log(membership.project, request.user, f'removed the paper "{title}"')
    messages.success(request, f'"{title}" was removed from the project. It is still in its owner\'s library.')
    return redirect('project_detail', project_id=project_id)


def _comment_tree(comments):
    children = defaultdict(list)
    for comment in comments:
        children[comment.parent_id].append(comment)
    for comment in comments:
        comment.children = children.get(comment.pk, [])
    return children.get(None, [])


@login_required
def project_paper(request, project_id, paper_id):
    """A paper inside a project, with its threaded discussion."""
    membership = get_membership(request, project_id)
    project = membership.project
    link = get_object_or_404(
        ProjectPaper.objects.select_related('paper__uploaded_by__profile', 'added_by__profile'),
        project=project, paper_id=paper_id,
    )
    paper = link.paper
    form = CommentForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        parent = None
        parent_id = form.cleaned_data.get('parent_id')
        if parent_id:
            parent = get_object_or_404(Comment, pk=parent_id, project=project, paper=paper)
        comment = form.save(commit=False)
        comment.project, comment.paper, comment.author, comment.parent = project, paper, request.user, parent
        comment.save()
        url = f'{reverse("project_paper", args=[project.pk, paper.pk])}#comment-{comment.pk}'
        if parent:
            events.notify(parent.author, f'{_name(request.user)} replied to your comment on "{paper.title}".', url, actor=request.user)
            events.log(project, request.user, f'replied on "{paper.title}"', url)
        else:
            events.log(project, request.user, f'commented on "{paper.title}"', url)
        messages.success(request, 'Reply posted.' if parent else 'Comment posted.')
        return redirect(url)
    comments = list(
        Comment.objects.filter(project=project, paper=paper).select_related('author__profile')
    )
    from insights.services import similar_papers

    context = {
        'project': project,
        'membership': membership,
        'tab': 'overview',
        'link': link,
        'paper': paper,
        'thread': _comment_tree(comments),
        'comment_count': len(comments),
        'form': form,
        'similar': similar_papers(paper, request.user, limit=3),
        'can_remove': membership.is_owner or (membership.can_edit and link.added_by_id == request.user.id),
    }
    return render(request, 'projects/paper.html', context)


@login_required
@require_POST
def comment_delete(request, project_id, comment_id):
    membership = get_membership(request, project_id)
    comment = get_object_or_404(Comment, pk=comment_id, project_id=project_id)
    if not (comment.author_id == request.user.id or membership.is_owner or request.user.is_staff):
        raise PermissionDenied('You can only delete your own comments.')
    paper_id = comment.paper_id
    comment.delete()
    messages.success(request, 'Comment deleted.')
    return redirect('project_paper', project_id=project_id, paper_id=paper_id)


# --- Tasks ------------------------------------------------------------------

@login_required
def task_board(request, project_id):
    membership = get_membership(request, project_id)
    project = membership.project
    form = TaskForm(request.POST or None, project=project, initial={'status': Task.TODO})
    if request.method == 'POST':
        require_editor(membership)
        if form.is_valid():
            task = form.save(commit=False)
            task.project, task.created_by = project, request.user
            task.save()
            url = reverse('task_board', args=[project.pk])
            events.log(project, request.user, f'created the task "{task.title}"', url)
            if task.assignee:
                events.notify(task.assignee, f'{_name(request.user)} assigned you "{task.title}" in {project.title}.', url, actor=request.user)
            messages.success(request, 'Task added.')
            return redirect('task_board', project_id=project.pk)
    tasks = project.tasks.select_related('assignee__profile')
    only_mine = request.GET.get('mine') == '1'
    if only_mine:
        tasks = tasks.filter(assignee=request.user)
    columns = [(key, label, [t for t in tasks if t.status == key]) for key, label in Task.STATUS]
    return render(
        request,
        'projects/tasks.html',
        {'project': project, 'membership': membership, 'tab': 'tasks', 'form': form, 'columns': columns, 'only_mine': only_mine, 'statuses': Task.STATUS},
    )


@login_required
def task_edit(request, project_id, task_id):
    membership = get_membership(request, project_id)
    require_editor(membership)
    task = get_object_or_404(Task, pk=task_id, project_id=project_id)
    previous_assignee = task.assignee_id
    form = TaskForm(request.POST or None, instance=task, project=membership.project)
    if request.method == 'POST' and form.is_valid():
        task = form.save()
        url = reverse('task_board', args=[project_id])
        if task.assignee and task.assignee_id != previous_assignee:
            events.notify(task.assignee, f'{_name(request.user)} assigned you "{task.title}" in {membership.project.title}.', url, actor=request.user)
        events.log(membership.project, request.user, f'updated the task "{task.title}"', url)
        messages.success(request, 'Task updated.')
        return redirect('task_board', project_id=project_id)
    return render(
        request,
        'projects/task_form.html',
        {'project': membership.project, 'membership': membership, 'tab': 'tasks', 'form': form, 'task': task},
    )


@login_required
@require_POST
def task_move(request, project_id, task_id):
    membership = get_membership(request, project_id)
    require_editor(membership)
    task = get_object_or_404(Task, pk=task_id, project_id=project_id)
    status = request.POST.get('status')
    if status not in dict(Task.STATUS):
        return JsonResponse({'ok': False, 'error': 'Unknown status'}, status=400)
    if status != task.status:
        task.status = status
        task.save(update_fields=['status', 'updated_at'])
        events.log(membership.project, request.user, f'moved "{task.title}" to {task.get_status_display()}', reverse('task_board', args=[project_id]))
    if 'application/json' in request.headers.get('Accept', ''):
        return JsonResponse({'ok': True, 'status': task.status, 'label': task.get_status_display()})
    return redirect('task_board', project_id=project_id)


@login_required
@require_POST
def task_delete(request, project_id, task_id):
    membership = get_membership(request, project_id)
    require_editor(membership)
    task = get_object_or_404(Task, pk=task_id, project_id=project_id)
    task.delete()
    events.log(membership.project, request.user, f'deleted the task "{task.title}"')
    messages.success(request, 'Task deleted.')
    return redirect('task_board', project_id=project_id)


# --- Activity and notifications --------------------------------------------

@login_required
def project_activity(request, project_id):
    membership = get_membership(request, project_id)
    activities = membership.project.activities.select_related('actor__profile')[:200]
    return render(
        request,
        'projects/activity.html',
        {'project': membership.project, 'membership': membership, 'tab': 'activity', 'activities': activities},
    )


@login_required
def notification_list(request):
    notes = request.user.notifications.all()[:100]
    return render(request, 'projects/notifications.html', {'notes': notes})


@login_required
def notification_open(request, pk):
    note = get_object_or_404(Notification, pk=pk, user=request.user)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=['is_read'])
    if note.url and url_has_allowed_host_and_scheme(note.url, {request.get_host()}, request.is_secure()):
        return redirect(note.url)
    return redirect('notification_list')


@login_required
@require_POST
def notifications_mark_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, 'All notifications marked as read.')
    return redirect(_safe_next(request, reverse('notification_list')))
