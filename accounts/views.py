from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import ProfileForm, SignUpForm, UserEmailForm


def home(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    return render(request, 'accounts/home.html')


def signup(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = SignUpForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(request, f'Welcome, {user.profile.display_name}! Your account is ready.')
        return redirect('dashboard')
    return render(request, 'accounts/signup.html', {'form': form})


@login_required
def profile(request):
    profile = request.user.profile
    if request.method == 'POST':
        user_form = UserEmailForm(request.POST, instance=request.user)
        profile_form = ProfileForm(request.POST, request.FILES, instance=profile)
        if user_form.is_valid() and profile_form.is_valid():
            user_form.save()
            profile_form.save()
            messages.success(request, 'Profile updated.')
            return redirect('profile')
    else:
        user_form = UserEmailForm(instance=request.user)
        profile_form = ProfileForm(instance=profile)
    stats = {
        'papers': request.user.paper_set.count(),
        'projects': request.user.memberships.count(),
        'tasks': request.user.assigned_tasks.exclude(status='done').count(),
    }
    return render(
        request,
        'accounts/profile.html',
        {'user_form': user_form, 'profile_form': profile_form, 'stats': stats},
    )


@login_required
def user_profile(request, username):
    person = get_object_or_404(User.objects.select_related('profile'), username=username, is_active=True)
    shared_projects = (
        person.memberships.filter(project__memberships__user=request.user)
        .select_related('project')
        .order_by('project__title')
    )
    return render(
        request,
        'accounts/user_profile.html',
        {'person': person, 'shared_projects': shared_projects},
    )


@login_required
def dashboard(request):
    from papers.models import Paper
    from projects.models import Activity, Membership, Task

    user = request.user
    my_tasks = (
        Task.objects.filter(assignee=user)
        .exclude(status=Task.DONE)
        .select_related('project')[:6]
    )
    stats = {
        'papers': Paper.objects.filter(uploaded_by=user).count(),
        'projects': Membership.objects.filter(user=user).count(),
        'open_tasks': Task.objects.filter(assignee=user).exclude(status=Task.DONE).count(),
        'done_tasks': Task.objects.filter(assignee=user, status=Task.DONE).count(),
    }
    context = {
        'stats': stats,
        'my_tasks': my_tasks,
        'recent_papers': Paper.objects.filter(uploaded_by=user)[:5],
        'projects': Membership.objects.filter(user=user).select_related('project')
        .order_by('-project__created_at')[:4],
        'activities': Activity.objects.filter(project__memberships__user=user)
        .select_related('actor__profile', 'project')[:8],
    }
    return render(request, 'accounts/dashboard.html', context)


@login_required
def search(request):
    """One search box for everything the user can see: papers, projects and tasks."""
    from papers.models import Paper
    from papers.views import search_papers
    from projects.models import Project, Task

    q = request.GET.get('q', '').strip()[:200]
    results = {'papers': [], 'shared_papers': [], 'projects': [], 'tasks': []}
    if q:
        user = request.user
        results['papers'] = list(search_papers(Paper.objects.filter(uploaded_by=user), q)[:20])
        results['shared_papers'] = list(
            search_papers(
                Paper.objects.filter(project_links__project__memberships__user=user).exclude(uploaded_by=user),
                q,
            )[:20]
        )
        projects = Project.objects.filter(memberships__user=user)
        tasks = Task.objects.filter(project__memberships__user=user).select_related('project', 'assignee__profile')
        for word in q.split():
            projects = projects.filter(Q(title__icontains=word) | Q(description__icontains=word))
            tasks = tasks.filter(Q(title__icontains=word) | Q(description__icontains=word))
        results['projects'] = list(projects.distinct()[:20])
        results['tasks'] = list(tasks.distinct()[:20])
    total = sum(len(v) for v in results.values())
    return render(request, 'accounts/search.html', {'q': q, 'results': results, 'total': total})
