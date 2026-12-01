from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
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
