from django.contrib import admin

from .models import Paper, Tag


@admin.register(Paper)
class PaperAdmin(admin.ModelAdmin):
    list_display = ('title', 'year', 'source', 'uploaded_by', 'created_at')
    list_filter = ('source', 'year')
    search_fields = ('title', 'authors', 'abstract', 'arxiv_id')
    filter_horizontal = ('tags',)
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('uploaded_by',)


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ('name',)
