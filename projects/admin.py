from django.contrib import admin

from .models import Activity, Comment, Membership, Notification, Project, ProjectPaper, Task


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    raw_id_fields = ('user',)


class ProjectPaperInline(admin.TabularInline):
    model = ProjectPaper
    extra = 0
    raw_id_fields = ('paper', 'added_by')


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('title', 'owner', 'created_at')
    search_fields = ('title', 'description', 'owner__username')
    inlines = [MembershipInline, ProjectPaperInline]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ('project', 'user', 'role', 'joined_at')
    list_filter = ('role',)
    search_fields = ('project__title', 'user__username')


@admin.register(ProjectPaper)
class ProjectPaperAdmin(admin.ModelAdmin):
    list_display = ('project', 'paper', 'added_by', 'added_at')
    search_fields = ('project__title', 'paper__title')


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('author', 'project', 'paper', 'short_text', 'created_at')
    search_fields = ('text', 'author__username', 'project__title')
    list_filter = ('created_at',)
    raw_id_fields = ('parent',)

    @admin.display(description='Comment')
    def short_text(self, obj):
        return obj.text[:80]


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'project', 'assignee', 'status', 'due_date')
    list_filter = ('status',)
    search_fields = ('title', 'project__title')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'message', 'is_read', 'created_at')
    list_filter = ('is_read',)


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ('project', 'actor', 'verb', 'created_at')
    search_fields = ('verb', 'project__title')
