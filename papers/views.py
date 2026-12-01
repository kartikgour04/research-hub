from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify

from projects.models import Membership, Project, ProjectPaper

from .forms import PaperForm
from .models import Paper, Tag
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


def search_papers(queryset, q):
    """Match every word of ``q`` against title, authors, abstract or tags."""
    for word in q.split():
        queryset = queryset.filter(
            Q(title__icontains=word)
            | Q(authors__icontains=word)
            | Q(abstract__icontains=word)
            | Q(tags__name__icontains=word)
        )
    return queryset.distinct()


@login_required
def paper_list(request):
    library = Paper.objects.filter(uploaded_by=request.user)
    q = request.GET.get('q', '').strip()
    tag = request.GET.get('tag', '').strip()
    sort = request.GET.get('sort', 'newest')
    if sort not in SORTS:
        sort = 'newest'

    papers = library
    if q:
        papers = search_papers(papers, q)
    if tag:
        papers = papers.filter(tags__name=tag)
    papers = papers.distinct().order_by(*SORTS[sort]).prefetch_related('tags')

    page = Paginator(papers, 12).get_page(request.GET.get('page'))
    context = {
        'page': page,
        'papers': page.object_list,
        'q': q,
        'tag': tag,
        'sort': sort,
        'total': library.count(),
        'tags': Tag.objects.filter(papers__uploaded_by=request.user)
        .annotate(total=Count('papers', distinct=True))
        .order_by('-total', 'name')[:15],
        'is_filtered': bool(q or tag),
    }
    return render(request, 'papers/list.html', context)


@login_required
def paper_add(request):
    form = PaperForm(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        paper = form.save(commit=False)
        paper.uploaded_by = request.user
        if paper.pdf:
            paper.source = 'upload'
        extracted = False
        if paper.pdf and not paper.abstract.strip():
            text = extract_pdf_text(form.cleaned_data['pdf'])
            if text:
                paper.abstract = text[:2000]
                extracted = True
        paper.save()
        paper.set_tags(form.tag_names())
        note = ' The abstract was filled in from the PDF.' if extracted else ''
        messages.success(request, f'Added "{paper.title}" to your library.{note}')
        return redirect(paper)
    return render(request, 'papers/form.html', {'form': form, 'is_new': True})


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
        'share_targets': share_targets,
    }
    return render(request, 'papers/detail.html', context)


@login_required
def paper_edit(request, pk):
    paper = _own_paper(request, pk)
    form = PaperForm(request.POST or None, request.FILES or None, instance=paper)
    if request.method == 'POST' and form.is_valid():
        paper = form.save()
        paper.set_tags(form.tag_names())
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
