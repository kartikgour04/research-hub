"""CrossRef API client: look up paper metadata by DOI."""
import re

import requests
from django.conf import settings

from .base import DiscoveryError, clean as _clean, get as _get

CROSSREF_URL = 'https://api.crossref.org/works/'


def normalise_doi(doi):
    doi = (doi or '').strip()
    doi = re.sub(r'^(https?://(dx\.)?doi\.org/|doi:)', '', doi, flags=re.IGNORECASE)
    return doi


def lookup_doi(doi):
    doi = normalise_doi(doi)
    if not re.match(r'^10\.\d{4,9}/\S+$', doi):
        raise DiscoveryError('That does not look like a DOI. DOIs start with "10.", e.g. 10.1038/nature14539.')
    params = {'mailto': settings.CROSSREF_MAILTO} if settings.CROSSREF_MAILTO else None
    response = _get(CROSSREF_URL + requests.utils.quote(doi, safe='/'), params=params)
    if response.status_code == 404:
        raise DiscoveryError('CrossRef has no record for that DOI.')
    if response.status_code != 200:
        raise DiscoveryError(f'CrossRef returned an error (HTTP {response.status_code}).')
    try:
        item = response.json()['message']
    except (ValueError, KeyError) as exc:
        raise DiscoveryError('CrossRef sent a response that could not be read.') from exc
    authors = []
    for person in item.get('author', []):
        name = ' '.join(p for p in (person.get('given'), person.get('family')) if p) or person.get('name', '')
        if name:
            authors.append(name)
    year = None
    for key in ('published-print', 'published-online', 'issued', 'created'):
        parts = (item.get(key) or {}).get('date-parts') or [[None]]
        if parts and parts[0] and parts[0][0]:
            year = parts[0][0]
            break
    abstract = re.sub(r'<[^>]+>', ' ', item.get('abstract', '') or '')
    abstract = re.sub(r'^\s*Abstract\s+', '', _clean(abstract), flags=re.IGNORECASE)
    return {
        'title': _clean(' '.join(item.get('title') or [])),
        'authors': ', '.join(authors),
        'year': year,
        'abstract': abstract,
        'doi': item.get('DOI', doi),
        'url': item.get('URL', f'https://doi.org/{doi}'),
        'journal': _clean(' '.join(item.get('container-title') or [])),
    }
