from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.http import require_POST

from .emails import send_verification_email
from .forms import ProfileForm, ResendVerificationForm, SignUpForm, UserEmailForm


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
        if user.is_active:  # email verification switched off
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            messages.success(request, f'Welcome, {user.profile.display_name}! Your account is ready.')
            return redirect('dashboard')
        request.session['pending_email'] = user.email
        if not send_verification_email(request, user):
            messages.error(request, 'Your account was created, but the email could not be sent. Try "Resend email" below.')
        return redirect('verification_sent')
    return render(request, 'accounts/signup.html', {'form': form})


def verification_sent(request):
    """'Check your inbox' page with a form to send the link again."""
    email = request.session.get('pending_email', '')
    form = ResendVerificationForm(initial={'email': email})
    return render(request, 'accounts/verification_sent.html', {'email': email, 'form': form})


@require_POST
def resend_verification(request):
    form = ResendVerificationForm(request.POST)
    if form.is_valid():
        email = form.cleaned_data['email'].strip().lower()
        request.session['pending_email'] = email
        key = f'verify-resend:{email}'
        if cache.get(key):
            messages.info(request, 'An email was sent less than a minute ago. Please check your inbox and spam folder.')
            return redirect('verification_sent')
        cache.set(key, True, 60)
        user = User.objects.filter(email__iexact=email, is_active=False, last_login__isnull=True).first()
        if user and not send_verification_email(request, user):
            messages.error(request, 'The email could not be sent right now. Please try again in a few minutes.')
            return redirect('verification_sent')
        # Same answer whether or not the address exists, so emails cannot be guessed.
        messages.success(request, 'If that address belongs to an unconfirmed account, a new link is on its way.')
    else:
        messages.error(request, 'Enter a valid email address.')
    return redirect('verification_sent')


def verify_email(request, uidb64, token):
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uidb64)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    if user is not None and not user.is_active and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save(update_fields=['is_active'])
        request.session.pop('pending_email', None)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        messages.success(request, f'Email confirmed. Welcome, {user.profile.display_name}!')
        return redirect('dashboard')
    if user is not None and user.is_active:
        messages.info(request, 'Your email is already confirmed. Please log in.')
        return redirect('login')
    return render(request, 'accounts/verification_invalid.html', {'form': ResendVerificationForm()}, status=400)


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
