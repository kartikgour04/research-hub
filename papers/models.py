import re
import uuid

from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse

from .validators import validate_pdf

AUTHOR_SPLIT = re.compile(r'\s*(?:,|;|\band\b|&)\s*', re.IGNORECASE)


def pdf_upload_to(instance, filename):
    # Random names so uploaded files cannot be guessed from the paper title.
    return f'papers/{uuid.uuid4().hex}.pdf'


def split_authors(authors):
    names = []
    for name in AUTHOR_SPLIT.split(authors or ''):
        name = ' '.join(name.split()).strip('. ')
        if name and name.lower() not in {'et al', 'et al.', 'others'}:
            names.append(name)
    return names


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @staticmethod
    def normalise(name):
        return ' '.join(name.lower().split())[:50]


class Paper(models.Model):
    SOURCES = [('manual', 'Manual'), ('upload', 'PDF upload'), ('arxiv', 'arXiv'), ('crossref', 'CrossRef'), ('seed', 'Sample data')]

    title = models.CharField(max_length=300)
    authors = models.CharField(max_length=500, help_text='Separate names with commas.')
    abstract = models.TextField(blank=True)
    year = models.PositiveIntegerField(null=True, blank=True)
    doi = models.CharField('DOI', max_length=120, blank=True)
    url = models.URLField('Link', max_length=300, blank=True)
    arxiv_id = models.CharField('arXiv ID', max_length=40, blank=True, db_index=True)
    pdf = models.FileField(upload_to=pdf_upload_to, blank=True, validators=[validate_pdf])
    keywords = models.CharField(
        max_length=300, blank=True, help_text='Keywords suggested by TF-IDF, comma separated.'
    )
    source = models.CharField(max_length=40, choices=SOURCES, default='manual')
    tags = models.ManyToManyField(Tag, blank=True, related_name='papers')
    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['title']), models.Index(fields=['year'])]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('paper_detail', args=[self.pk])

    @property
    def author_list(self):
        return split_authors(self.authors)

    @property
    def keyword_list(self):
        return [k.strip() for k in self.keywords.split(',') if k.strip()]

    @property
    def short_authors(self):
        names = self.author_list
        if len(names) > 3:
            return f'{", ".join(names[:3])} et al.'
        return ', '.join(names)

    @property
    def doi_url(self):
        return f'https://doi.org/{self.doi}' if self.doi else ''

    @property
    def link(self):
        return self.url or self.doi_url

    def set_tags(self, names):
        """Replace this paper's tags with the given names (creating tags as needed)."""
        tags = []
        for raw in names:
            name = Tag.normalise(raw)
            if name:
                tags.append(Tag.objects.get_or_create(name=name)[0])
        self.tags.set(tags)

    def add_tags(self, names):
        for raw in names:
            name = Tag.normalise(raw)
            if name:
                self.tags.add(Tag.objects.get_or_create(name=name)[0])


class Folder(models.Model):
    name = models.CharField(max_length=80)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='folders')
    papers = models.ManyToManyField(Paper, blank=True, related_name='folders')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        unique_together = ('owner', 'name')

    def __str__(self):
        return self.name
