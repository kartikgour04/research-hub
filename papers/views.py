from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from insights.services import refresh_keywords, similar_papers
from projects.models import Membership, Project, ProjectPaper

from . import citations
from .forms import FolderForm, PaperForm
from .models import Folder, Paper, Tag
from .pdf_text import extract_pdf_text

SORTS = {
    'newest': ('-created_at',),
    'oldest': ('created_at',),
    'year': (F('year').desc(nulls_last=True), '-created_at'),
    'title': ('title',),
}


def _own_paper(request, pk):
    """Only the uploader may change a paper."""
    return get_object_or_404(Paper, pk=pk, uploaded_by=request.user)


def _filtered_papers(request):
    papers = Paper.objects.filter(uploaded_by=request.user)
    filters = {
        'q': request.GET.get('q', '').strip(),
        'year': request.GET.get('year', '').strip(),
        'tag': request.GET.get('tag', '').strip(),
        'author': request.GET.get('author', '').strip(),
        'folder': request.GET.get('folder', '').strip(),
        'source': request.GET.get('source', '').strip(),
        'sort': request.GET.get('sort', 'newest'),
    }
    if filters['q']:
        q = filters['q']
        papers = papers.filter(
            Q(title__icontains=q)
            | Q(authors__icontains=q)
            | Q(abstract__icontains=q)
            | Q(keywords__icontains=q)
            | Q(tags__name__icontains=q)
        )
    if filters['year'].isdigit():
        papers = papers.filter(year=int(filters['year']))
    if filters['tag']:
        papers = papers.filter(tags__name=filters['tag'])
    if filters['author']:
        papers = papers.filter(authors__icontains=filters['author'])
    folder = None
    if filters['folder'].isdigit():
        folder = get_object_or_404(Folder, pk=filters['folder'], owner=request.user)
        papers = papers.filter(folders=folder)
    if filters['source'] in dict(Paper.SOURCES):
        papers = papers.filter(source=filters['source'])
    order = SORTS.get(filters['sort'], SORTS['newest'])
    return papers.distinct().order_by(*order), filters, folder


@login_required
def paper_list(request):
    papers, filters, folder = _filtered_papers(request)
    page = Paginator(papers.prefetch_related('tags'), 12).get_page(request.GET.get('page'))
    library = Paper.objects.filter(uploaded_by=request.user)
    context = {
        'page': page,
        'papers': page.object_list,
        'filters': filters,
        'q': filters['q'],
        'active_folder': folder,
        'total': library.count(),
        'years': library.exclude(year=None).values_list('year', flat=True).distinct().order_by('-year'),
        'tags': Tag.objects.filter(papers__uploaded_by=request.user)
        .annotate(total=Count('papers', distinct=True))
        .order_by('-total', 'name')[:30],
        'folders': Folder.objects.filter(owner=request.user).annotate(total=Count('papers')),
        'sources': Paper.SOURCES,
        'is_filtered': any(filters[k] for k in ('q', 'year', 'tag', 'author', 'folder', 'source')),
    }
    return render(request, 'papers/list.html', context)


@login_required
def paper_export(request):
    papers, _, _ = _filtered_papers(request)
    style = 'apa' if request.GET.get('style') == 'apa' else 'bibtex'
    body = citations.export(papers, style)
    extension = 'txt' if style == 'apa' else 'bib'
    response = HttpResponse(body, content_type='text/plain; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="library.{extension}"'
    return response


@login_required
def paper_add(request):
    prefill = request.session.pop('paper_prefill', None) if request.method == 'GET' else None
    form = PaperForm(request.POST or None, request.FILES or None, user=request.user, initial=prefill)
    if request.method == 'POST' and form.is_valid():
        paper = form.save(commit=False)
        paper.uploaded_by = request.user
        if request.POST.get('prefill_source') == 'crossref':
            paper.source = 'crossref'
        elif paper.pdf:
            paper.source = 'upload'
        extracted = False
        if paper.pdf and not paper.abstract.strip():
            text = extract_pdf_text(form.cleaned_data['pdf'])
            if text:
                paper.abstract = text[:2000]
                extracted = True
        paper.save()
        form.save_relations(paper)
        keywords = refresh_keywords(paper)
        note = ' The abstract was filled from the PDF text.' if extracted else ''
        if keywords:
            note += ' Suggested tags are ready below.'
        messages.success(request, f'Added "{paper.title}".{note}')
        return redirect(paper)
    return render(
        request,
        'papers/form.html',
        {'form': form, 'is_new': True, 'prefill_source': (prefill or {}).get('source', '')},
    )


@login_required
def paper_detail(request, pk):
    paper = get_object_or_404(
        Paper.objects.select_related('uploaded_by__profile').prefetch_related('tags'), pk=pk
    )
    is_owner = paper.uploaded_by_id == request.user.id
    shared_in = (
        ProjectPaper.objects.filter(paper=paper, project__memberships__user=request.user)
        .select_related('project')
        .distinct()
    )
    if not is_owner and not shared_in.exists():
        raise Http404('Paper not found')

    tag_names = {t.name for t in paper.tags.all()}
    share_targets = []
    if is_owner:
        share_targets = (
            Project.objects.filter(
                memberships__user=request.user, memberships__role__in=Membership.EDITOR_ROLES
            )
            .exclude(project_papers__paper=paper)
            .order_by('title')
        )
    context = {
        'paper': paper,
        'is_owner': is_owner,
        'shared_in': shared_in,
        'similar': similar_papers(paper, request.user),
        'suggested_tags': [k for k in paper.keyword_list if k not in tag_names],
        'folders': paper.folders.filter(owner=request.user),
        'share_targets': share_targets,
        'bibtex': citations.to_bibtex(paper),
        'apa': citations.to_apa(paper),
    }
    return render(request, 'papers/detail.html', context)


@login_required
def paper_edit(request, pk):
    paper = _own_paper(request, pk)
    old_text = (paper.title, paper.abstract)
    form = PaperForm(request.POST or None, request.FILES or None, instance=paper, user=request.user)
    if request.method == 'POST' and form.is_valid():
        paper = form.save()
        form.save_relations(paper)
        if (paper.title, paper.abstract) != old_text or not paper.keywords:
            refresh_keywords(paper)
        messages.success(request, 'Paper updated.')
        return redirect(paper)
    return render(request, 'papers/form.html', {'form': form, 'paper': paper, 'is_new': False})


@login_required
def paper_delete(request, pk):
    paper = _own_paper(request, pk)
    if request.method == 'POST':
        title = paper.title
        if paper.pdf:
            paper.pdf.delete(save=False)
        paper.delete()
        messages.success(request, f'Deleted "{title}".')
        return redirect('paper_list')
    return render(
        request,
        'confirm_delete.html',
        {
            'object_label': f'the paper "{paper.title}"',
            'warning': 'Its comments in every project will be deleted too.',
            'cancel_url': paper.get_absolute_url(),
        },
    )


@login_required
@require_POST
def paper_apply_tags(request, pk):
    paper = _own_paper(request, pk)
    chosen = request.POST.getlist('keyword') or paper.keyword_list
    allowed = set(paper.keyword_list)
    names = [k for k in chosen if k in allowed]
    paper.add_tags(names)
    if names:
        messages.success(request, f'Added tag(s): {", ".join(names)}.')
    return redirect(paper)


@login_required
@require_POST
def paper_refresh_keywords(request, pk):
    paper = _own_paper(request, pk)
    keywords = refresh_keywords(paper)
    messages.info(request, f'Keywords recalculated: {", ".join(keywords) or "none found"}.')
    return redirect(paper)


def _can_view(paper, user):
    return paper.uploaded_by_id == user.id or ProjectPaper.objects.filter(
        paper=paper, project__memberships__user=user
    ).exists()


@login_required
def paper_pdf(request, pk):
    paper = get_object_or_404(Paper, pk=pk)
    if not paper.pdf or not _can_view(paper, request.user):
        raise Http404('PDF not found')
    try:
        handle = paper.pdf.open('rb')
    except FileNotFoundError:
        raise Http404('The PDF file is missing from storage.')
    filename = f'{slugify(paper.title)[:80] or "paper"}.pdf'
    return FileResponse(handle, content_type='application/pdf', filename=filename)


@login_required
def paper_cite(request, pk, style):
    paper = get_object_or_404(Paper, pk=pk)
    if not _can_view(paper, request.user):
        raise Http404
    if style not in {'bibtex', 'apa'}:
        raise Http404
    body = citations.export([paper], style)
    extension = 'bib' if style == 'bibtex' else 'txt'
    response = HttpResponse(body, content_type='text/plain; charset=utf-8')
    name = slugify(paper.title)[:60] or 'citation'
    response['Content-Disposition'] = f'attachment; filename="{name}.{extension}"'
    return response


# --- Folders ----------------------------------------------------------------

@login_required
def folder_list(request):
    form = FolderForm(request.POST or None, owner=request.user)
    if request.method == 'POST' and form.is_valid():
        folder = form.save(commit=False)
        folder.owner = request.user
        folder.save()
        messages.success(request, f'Folder "{folder.name}" created.')
        return redirect('folder_list')
    folders = Folder.objects.filter(owner=request.user).annotate(total=Count('papers'))
    return render(request, 'papers/folders.html', {'form': form, 'folders': folders})


@login_required
@require_POST
def folder_rename(request, pk):
    folder = get_object_or_404(Folder, pk=pk, owner=request.user)
    form = FolderForm(request.POST, instance=folder, owner=request.user)
    if form.is_valid():
        form.save()
        messages.success(request, 'Folder renamed.')
    else:
        messages.error(request, ' '.join(form.errors.get('name', ['Could not rename folder.'])))
    return redirect('folder_list')


@login_required
@require_POST
def folder_delete(request, pk):
    folder = get_object_or_404(Folder, pk=pk, owner=request.user)
    folder.delete()
    messages.success(request, f'Folder "{folder.name}" deleted. Its papers are still in your library.')
    return redirect('folder_list')
