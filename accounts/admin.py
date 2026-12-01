from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import User

from .models import Profile


class ProfileInline(admin.StackedInline):
    model = Profile
    can_delete = False
    extra = 0


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'full_name', 'institution')
    search_fields = ('user__username', 'full_name', 'institution', 'interests')


class UserAdmin(BaseUserAdmin):
    inlines = [ProfileInline]
    list_display = ('username', 'email', 'is_active', 'is_staff', 'date_joined')
    actions = ['disable_users', 'enable_users']

    @admin.action(description='Disable selected users')
    def disable_users(self, request, queryset):
        updated = queryset.exclude(pk=request.user.pk).update(is_active=False)
        self.message_user(request, f'{updated} user(s) disabled.')

    @admin.action(description='Enable selected users')
    def enable_users(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} user(s) enabled.')


admin.site.unregister(User)
admin.site.register(User, UserAdmin)
