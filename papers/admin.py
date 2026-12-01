from django.contrib import admin

from .models import Folder, Paper, Tag


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ('title', 'year', 'source', 'uploaded_by', 'created_at')
    list_filter = ('source', 'year')
    search_fields = ('title', 'authors', 'abstract', 'doi', 'arxiv_id')
    filter_horizontal = ('tags',)
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('uploaded_by',)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'created_at')
    search_fields = ('name', 'owner__username')
    filter_horizontal = ('papers',)
