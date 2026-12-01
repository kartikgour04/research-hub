from django import forms
from django.contrib.auth.models import User
from django.db.models import Q

from .models import Comment, Membership, Project, Task


class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ('title', 'description')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'e.g. Literature review on transformers'}),
            'description': forms.Textarea(attrs={'rows': 4, 'placeholder': 'What is this project about?'}),
        }


class InviteForm(forms.Form):
    username = forms.CharField(
        label='Username or email', max_length=150,
        widget=forms.TextInput(attrs={'placeholder': 'e.g. ravi or ravi@example.com'}),
    )
    role = forms.ChoiceField(
        choices=[(Membership.MEMBER, 'Member'), (Membership.REVIEWER, 'Reviewer')],
        initial=Membership.MEMBER,
    )

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.project = project

    def clean_username(self):
        value = self.cleaned_data['username'].strip()
        user = User.objects.filter(Q(username__iexact=value) | Q(email__iexact=value), is_active=True).first()
        if user is None:
            raise forms.ValidationError('No active user with that username or email.')
        if Membership.objects.filter(project=self.project, user=user).exists():
            raise forms.ValidationError(f'{user.username} is already in this project.')
        self.invitee = user
        return value


class RoleForm(forms.Form):
    role = forms.ChoiceField(choices=[(Membership.MEMBER, 'Member'), (Membership.REVIEWER, 'Reviewer')])


class CommentForm(forms.ModelForm):
    parent_id = forms.IntegerField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Comment
        fields = ('text',)
        labels = {'text': ''}
        widgets = {'text': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Share a thought, question or finding…'})}


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = ('title', 'description', 'assignee', 'status', 'due_date')
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': 'What needs to be done?'}),
            'description': forms.Textarea(attrs={'rows': 2, 'placeholder': 'Optional details…'}),
            'due_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
        }
        labels = {'due_date': 'Due date', 'assignee': 'Assign to'}

    def __init__(self, *args, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Status is optional on the form: new tasks start in "To do".
        self.fields['status'].required = False
        members = User.objects.filter(memberships__project=project).order_by('username')
        self.fields['assignee'].queryset = members
        self.fields['assignee'].label_from_instance = lambda u: u.profile.display_name if hasattr(u, 'profile') else u.username
        self.fields['assignee'].empty_label = 'Unassigned'

    def clean_status(self):
        return self.cleaned_data.get('status') or self.instance.status or Task.TODO


class AddPaperForm(forms.Form):
    paper = forms.ModelChoiceField(queryset=None, empty_label='Choose a paper from your library')

    def __init__(self, *args, user=None, project=None, **kwargs):
        super().__init__(*args, **kwargs)
        from papers.models import Paper

        self.fields['paper'].queryset = (
            Paper.objects.filter(uploaded_by=user).exclude(project_links__project=project).order_by('title')
        )
