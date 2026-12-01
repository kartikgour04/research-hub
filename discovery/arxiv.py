"""arXiv API client: search preprints and parse the Atom feed."""
import re
import xml.etree.ElementTree as ET

from .base import DiscoveryError, clean as _clean, get as _get

ATOM = {'a': 'http://www.w3.org/2005/Atom', 'arxiv': 'http://arxiv.org/schemas/atom'}
ARXIV_URL = 'https://export.arxiv.org/api/query'


def _arxiv_query(query):
    query = query.strip()
    if re.fullmatch(r'(arxiv:)?\d{4}\.\d{4,5}(v\d+)?', query, re.IGNORECASE):
        return {'id_list': re.sub(r'^arxiv:', '', query, flags=re.IGNORECASE)}
    if ':' in query:  # advanced users can write arXiv syntax, e.g. au:hinton
        return {'search_query': query}
    words = [w for w in re.findall(r'[\w\-]+', query) if w]
    return {'search_query': ' AND '.join(f'all:{w}' for w in words) or 'all:*'}


def parse_arxiv(xml_bytes):
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise DiscoveryError('arXiv sent a response that could not be read.') from exc
    results = []
    for entry in root.findall('a:entry', ATOM):
        title = entry.find('a:title', ATOM)
        if title is None or not _clean(title.text) or _clean(title.text) == 'Error':
            continue
        abs_url = _clean(entry.findtext('a:id', '', ATOM))
        arxiv_id = re.sub(r'v\d+$', '', abs_url.rsplit('/abs/', 1)[-1]) if '/abs/' in abs_url else ''
        pdf_url = ''
        for link in entry.findall('a:link', ATOM):
            if link.get('title') == 'pdf':
                pdf_url = link.get('href', '')
        published = entry.findtext('a:published', '', ATOM)
        categories = [c.get('term') for c in entry.findall('a:category', ATOM) if c.get('term')]
        results.append({
            'arxiv_id': arxiv_id,
            'title': _clean(title.text),
            'abstract': _clean(entry.findtext('a:summary', '', ATOM)),
            'authors': ', '.join(
                _clean(a.findtext('a:name', '', ATOM)) for a in entry.findall('a:author', ATOM)
            ),
            'year': int(published[:4]) if published[:4].isdigit() else None,
            'url': f'https://arxiv.org/abs/{arxiv_id}' if arxiv_id else abs_url,
            'pdf_url': pdf_url,
            'doi': _clean(entry.findtext('arxiv:doi', '', ATOM)),
            'categories': categories[:4],
        })
    return results


def search_arxiv(query, max_results=10, start=0, sort='relevance'):
    params = {
        **_arxiv_query(query),
        'start': max(0, int(start)),
        'max_results': max(1, min(int(max_results), 50)),
        'sortBy': sort if sort in {'relevance', 'submittedDate', 'lastUpdatedDate'} else 'relevance',
        'sortOrder': 'descending',
    }
    response = _get(ARXIV_URL, params=params)
    if response.status_code != 200:
        raise DiscoveryError(f'arXiv returned an error (HTTP {response.status_code}). Please try again later.')
    return parse_arxiv(response.content)
