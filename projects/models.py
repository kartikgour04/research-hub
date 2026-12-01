from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone

from papers.models import Paper


class Project(models.Model):
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='owned_projects')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('project_detail', args=[self.pk])


class Membership(models.Model):
    OWNER, MEMBER, REVIEWER = 'owner', 'member', 'reviewer'
    ROLES = [(OWNER, 'Owner'), (MEMBER, 'Member'), (REVIEWER, 'Reviewer')]
    # Roles that may add papers and manage tasks. Reviewers can only read and comment.
    EDITOR_ROLES = (OWNER, MEMBER)

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField(max_length=10, choices=ROLES, default=MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # The unique constraint also gives the (project, user) index from the design.
        unique_together = ('project', 'user')
        ordering = ['joined_at']

    def __str__(self):
        return f'{self.user} in {self.project} ({self.role})'

    @property
    def is_owner(self):
        return self.role == self.OWNER

    @property
    def can_edit(self):
        return self.role in self.EDITOR_ROLES


class ProjectPaper(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='project_papers')
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name='project_links')
    added_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('project', 'paper')
        ordering = ['-added_at']

    def __str__(self):
        return f'{self.paper} in {self.project}'


class Comment(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='comments')
    paper = models.ForeignKey(Paper, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.TextField()
    parent = models.ForeignKey(
        'self', null=True, blank=True, on_delete=models.CASCADE, related_name='replies'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.author}: {self.text[:40]}'


class Task(models.Model):
    TODO, DOING, DONE = 'todo', 'doing', 'done'
    STATUS = [(TODO, 'To do'), (DOING, 'Doing'), (DONE, 'Done')]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='tasks')
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    assignee = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='assigned_tasks'
    )
    status = models.CharField(max_length=10, choices=STATUS, default=TODO)
    due_date = models.DateField(null=True, blank=True)
    created_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='created_tasks'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [models.F('due_date').asc(nulls_last=True), 'created_at']

    def __str__(self):
        return self.title

    @property
    def is_overdue(self):
        return bool(self.due_date and self.status != self.DONE and self.due_date < timezone.localdate())


class Notification(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    message = models.CharField(max_length=255)
    url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['user', 'is_read'])]

    def __str__(self):
        return self.message


class Activity(models.Model):
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='activities')
    actor = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    verb = models.CharField(max_length=255)
    url = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'activities'

    def __str__(self):
        return f'{self.actor} {self.verb}'
