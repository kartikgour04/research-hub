import hashlib

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from insights.services import refresh_keywords
from papers.models import Paper

from .arxiv import search_arxiv
from .base import DiscoveryError
from .crossref import lookup_doi
from .forms import ArxivImportForm

PAGE_SIZE = 10


def _cached_search(query, start, sort):
    key = 'arxiv:' + hashlib.sha1(f'{query}|{start}|{sort}'.encode()).hexdigest()
    results = cache.get(key)
    if results is None:
        results = search_arxiv(query, max_results=PAGE_SIZE, start=start, sort=sort)
        cache.set(key, results, 60 * 10)  # be polite to arXiv: reuse recent answers
    return [dict(r) for r in results]


@login_required
def discover(request):
    query = request.GET.get('q', '').strip()[:200]
    sort = request.GET.get('sort', 'relevance')
    try:
        start = max(0, int(request.GET.get('start', 0)))
    except ValueError:
        start = 0
    results, error = [], ''
    if query:
        try:
            results = _cached_search(query, start, sort)
        except DiscoveryError as exc:
            error = str(exc)
    ids = [r['arxiv_id'] for r in results if r['arxiv_id']]
    imported = dict(
        Paper.objects.filter(uploaded_by=request.user, arxiv_id__in=ids).values_list('arxiv_id', 'pk')
    )
    for result in results:
        result['imported_pk'] = imported.get(result['arxiv_id'])
        result['categories_csv'] = ', '.join(result['categories'])
    context = {
        'q': query,
        'sort': sort,
        'start': start,
        'results': results,
        'error': error,
        'prev_start': max(0, start - PAGE_SIZE) if start else None,
        'next_start': start + PAGE_SIZE if len(results) == PAGE_SIZE else None,
        'page_number': start // PAGE_SIZE + 1,
    }
    return render(request, 'discovery/search.html', context)


@login_required
@require_POST
def import_arxiv(request):
    back = request.POST.get('next') or reverse('discover')
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
        back = reverse('discover')
    form = ArxivImportForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'That arXiv result could not be imported.')
        return redirect(back)
    data = form.cleaned_data
    existing = Paper.objects.filter(uploaded_by=request.user, arxiv_id=data['arxiv_id']).first()
    if existing:
        messages.info(request, f'"{existing.title}" is already in your library.')
        return redirect(back)
    paper = Paper.objects.create(
        title=data['title'],
        authors=data['authors'] or 'Unknown',
        abstract=data['abstract'],
        year=data['year'],
        url=data['url'],
        doi=data['doi'],
        arxiv_id=data['arxiv_id'],
        source='arxiv',
        uploaded_by=request.user,
    )
    paper.add_tags(c for c in data['categories'].split(',') if c.strip())
    refresh_keywords(paper)
    messages.success(request, f'Imported "{paper.title}" into your library.')
    return redirect(back)


@login_required
def doi_lookup(request):
    doi = request.GET.get('doi', '').strip()
    if not doi:
        return redirect('paper_add')
    try:
        data = lookup_doi(doi)
    except DiscoveryError as exc:
        messages.error(request, str(exc))
        return redirect('paper_add')
    existing = Paper.objects.filter(uploaded_by=request.user, doi__iexact=data['doi']).first()
    if existing:
        messages.info(request, 'This DOI is already in your library.')
        return redirect(existing)
    data['source'] = 'crossref'
    request.session['paper_prefill'] = data
    note = '' if data['abstract'] else ' CrossRef had no abstract, so add one if you can.'
    messages.success(request, f'Filled the form from CrossRef. Check the details and save.{note}')
    return redirect('paper_add')
