from django import forms
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from papers.models import Paper
from papers.pdf_text import extract_pdf_text
from papers.validators import validate_pdf
from projects.models import Activity, Comment, Membership, Task

from . import services


@login_required
def dashboard(request):
    site_wide = request.user.is_staff and request.GET.get('scope') == 'site'
    if site_wide:
        papers = Paper.objects.all()
        tasks = Task.objects.all()
    else:
        papers = Paper.objects.filter(uploaded_by=request.user)
        tasks = Task.objects.filter(project__memberships__user=request.user)

    charts = {
        'perYear': services.papers_per_year(papers),
        'keywords': services.top_keywords(papers),
        'authors': services.top_authors(papers),
        'tasks': services.tasks_by_status(tasks),
    }
    my_tasks = (
        Task.objects.filter(assignee=request.user)
        .exclude(status=Task.DONE)
        .select_related('project')[:6]
    )
    stats = {
        'papers': papers.count(),
        'projects': Membership.objects.filter(user=request.user).count(),
        'open_tasks': Task.objects.filter(assignee=request.user).exclude(status=Task.DONE).count(),
        'comments': Comment.objects.filter(project__memberships__user=request.user).count(),
    }
    context = {
        'site_wide': site_wide,
        'charts': charts,
        'has_chart_data': any(charts[k] for k in ('perYear', 'keywords', 'authors')),
        'stats': stats,
        'my_tasks': my_tasks,
        'recent_papers': papers.select_related('uploaded_by')[:5],
        'top_tags': services.top_tags(papers),
        'activities': Activity.objects.filter(project__memberships__user=request.user)
        .select_related('actor__profile', 'project')[:8],
    }
    return render(request, 'insights/dashboard.html', context)


class SimilarityForm(forms.Form):
    text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 8, 'placeholder': 'Paste an abstract, a draft paragraph or your research idea…'}),
    )
    pdf = forms.FileField(required=False, validators=[validate_pdf], help_text='Or upload a PDF (text is read from the first pages).')

    def clean(self):
        data = super().clean()
        if not data.get('text', '').strip() and not data.get('pdf'):
            raise forms.ValidationError('Paste some text or choose a PDF.')
        return data


@login_required
def similarity_check(request):
    form = SimilarityForm(request.POST or None, request.FILES or None)
    results = None
    source_note = ''
    if request.method == 'POST' and form.is_valid():
        text = form.cleaned_data.get('text', '').strip()
        if form.cleaned_data.get('pdf'):
            pdf_text = extract_pdf_text(form.cleaned_data['pdf'], max_pages=5, max_chars=8000)
            if pdf_text:
                text = f'{text} {pdf_text}'.strip()
                source_note = 'Compared using text read from the PDF.'
            elif not text:
                source_note = 'No text could be read from that PDF (it may be scanned).'
        results = services.similarity_check(text, request.user) if text else []
    return render(
        request,
        'insights/similarity.html',
        {'form': form, 'results': results, 'source_note': source_note},
    )


@login_required
def coauthor_network(request):
    scope = request.GET.get('scope', 'library')
    if scope == 'shared':
        papers = services.accessible_papers(request.user)
    else:
        scope = 'library'
        papers = Paper.objects.filter(uploaded_by=request.user)
    graph = services.coauthor_graph(papers)
    return render(
        request,
        'insights/network.html',
        {'graph': graph, 'scope': scope, 'paper_count': papers.count()},
    )
