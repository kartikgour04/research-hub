"""The intelligence layer: TF-IDF recommendations, keyword extraction and analytics."""
import logging
import re
from collections import Counter
from itertools import combinations

import numpy as np
from django.core.cache import cache
from django.db.models import Count, Max, Q
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from papers.models import Paper, split_authors

logger = logging.getLogger(__name__)

# Words that appear in almost every abstract and make poor keywords.
ACADEMIC_STOP_WORDS = {
    'paper', 'propose', 'proposed', 'proposes', 'present', 'presents', 'presented',
    'approach', 'approaches', 'result', 'results', 'show', 'shows', 'shown', 'using',
    'use', 'used', 'uses', 'based', 'new', 'novel', 'work', 'works', 'method', 'methods',
    'study', 'studies', 'introduce', 'introduces', 'introduced', 'achieve', 'achieves',
    'achieved', 'state', 'art', 'demonstrate', 'demonstrates', 'significantly', 'existing',
    'previous', 'prior', 'large', 'different', 'various', 'number', 'able', 'make', 'makes',
    'allows', 'provide', 'provides', 'obtain', 'obtained', 'given', 'way', 'ways',
    'need', 'needs', 'worth', 'faster', 'apart', 'produce', 'produces', 'range', 'pre',
    'simple', 'effective', 'efficient', 'improve', 'improves', 'improving', 'better', 'strong',
    'high', 'low', 'small', 'times', 'jointly', 'tell', 'just', 'like', 'learn', 'learns',
}
STOP_SET = frozenset(ENGLISH_STOP_WORDS | ACADEMIC_STOP_WORDS)
STOP_WORDS = sorted(STOP_SET)
TOKEN_PATTERN = r'(?u)\b[a-zA-Z][a-zA-Z]+\b'
WORD_RE = re.compile(TOKEN_PATTERN)


def _singular(word):
    """Very light plural folding so 'transformers' and 'transformer' match."""
    if len(word) > 4 and word.endswith('ies'):
        return word[:-3] + 'y'
    if len(word) > 3 and word.endswith('s') and not word.endswith(('ss', 'us', 'is')):
        return word[:-1]
    return word


def similarity_tokens(text):
    return [_singular(w) for w in WORD_RE.findall(text.lower()) if w not in STOP_SET]

# Upper bound on how many papers are vectorised per request.
MAX_POOL = 2000
CACHE_SECONDS = 60 * 30


def paper_text(paper):
    """Text used for similarity: the title counts twice because it is dense with signal."""
    return f'{paper.title} {paper.title} {paper.abstract}'


def accessible_papers(user):
    """Papers a user may open: their own library plus papers shared into their projects."""
    return Paper.objects.filter(
        Q(uploaded_by=user) | Q(project_links__project__memberships__user=user)
    ).distinct()


def _vectorizer(**kwargs):
    return TfidfVectorizer(
        stop_words=STOP_WORDS, token_pattern=TOKEN_PATTERN, sublinear_tf=True, **kwargs
    )


def _rank(texts, query_index, min_score):
    vectorizer = TfidfVectorizer(tokenizer=similarity_tokens, token_pattern=None, lowercase=False, sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:  # empty vocabulary, e.g. every text is blank
        return []
    scores = cosine_similarity(matrix[query_index], matrix).flatten()
    return [
        (int(i), round(float(scores[i]), 2))
        for i in scores.argsort()[::-1]
        if i != query_index and scores[i] > min_score
    ]


def similar_papers(paper, user=None, limit=5):
    """Return up to ``limit`` (paper, score) pairs most similar to ``paper``.

    Candidates are the papers the viewing user can access, so suggestions never
    reveal another person's private library.
    """
    viewer = user or paper.uploaded_by
    pool_qs = accessible_papers(viewer)
    stats = pool_qs.aggregate(total=Count('id', distinct=True), latest=Max('updated_at'))
    if (stats['total'] or 0) < 2:
        return []
    latest = stats['latest'].timestamp() if stats['latest'] else 0
    key = f'similar:{viewer.pk}:{paper.pk}:{stats["total"]}:{latest}:{paper.updated_at.timestamp()}'

    cached = cache.get(key)
    if cached is None:
        pool = list(pool_qs.order_by('-created_at')[:MAX_POOL])
        if paper.pk not in {p.pk for p in pool}:
            pool.append(paper)
        index = next(i for i, p in enumerate(pool) if p.pk == paper.pk)
        title = paper.title.strip().lower()
        cached = []
        for i, score in _rank([paper_text(p) for p in pool], index, min_score=0.01):
            if pool[i].title.strip().lower() == title:
                continue  # the same paper imported by another member
            cached.append((pool[i].pk, score))
            if len(cached) >= limit:
                break
        cache.set(key, cached, CACHE_SECONDS)

    by_id = Paper.objects.in_bulk([pk for pk, _ in cached])
    return [(by_id[pk], score) for pk, score in cached if pk in by_id][:limit]


def extract_keywords(paper, count=5):
    """Top TF-IDF terms of a paper, measured against the whole stored corpus.

    Only terms that occur in this paper can score above zero, so the result never
    contains words from other people's papers.
    """
    own_title = paper.title.strip().lower()
    others = {}
    for title, abstract in (
        Paper.objects.exclude(pk=paper.pk).order_by('-created_at').values_list('title', 'abstract')[:MAX_POOL]
    ):
        key = title.strip().lower()
        if key != own_title:  # copies of the same paper in other libraries would skew the counts
            others.setdefault(key, f'{title} {title} {abstract}')
    corpus = list(others.values()) + [paper_text(paper)]
    vectorizer = _vectorizer(ngram_range=(1, 2))
    try:
        matrix = vectorizer.fit_transform(corpus)
    except ValueError:
        return []
    row = matrix[-1].toarray()[0]
    terms = vectorizer.get_feature_names_out()
    doc_freq = np.asarray((matrix > 0).sum(axis=0)).ravel()
    chosen, used = [], set()
    for i in row.argsort()[::-1]:
        if row[i] <= 0 or len(chosen) >= count:
            break
        term = terms[i]
        if ' ' in term and doc_freq[i] < 2:
            continue  # a two-word phrase must recur across papers to count as a keyword
        words = {_singular(w) for w in term.split()}
        if words & used:
            continue  # skip "attention" once "self attention" is in, and plural twins
        chosen.append(term)
        used |= words
    return chosen


def refresh_keywords(paper):
    paper.keywords = ', '.join(extract_keywords(paper))
    Paper.objects.filter(pk=paper.pk).update(keywords=paper.keywords)
    return paper.keyword_list


def similarity_check(text, user, limit=10):
    """Compare free text (or text pulled from a PDF) against a user's accessible papers."""
    pool = list(accessible_papers(user).order_by('-created_at')[:MAX_POOL])
    if not pool or not text.strip():
        return []
    texts = [paper_text(p) for p in pool] + [text]
    return [(pool[i], score) for i, score in _rank(texts, len(pool), min_score=0.03)][:limit]


# --- Analytics --------------------------------------------------------------

def papers_per_year(papers):
    return list(
        papers.exclude(year__isnull=True)
        .values('year')
        .annotate(total=Count('id', distinct=True))
        .order_by('year')
    )


def top_keywords(papers, limit=10):
    counter = Counter()
    for keywords in papers.values_list('keywords', flat=True):
        counter.update(k.strip() for k in keywords.split(',') if k.strip())
    return [{'name': k, 'total': n} for k, n in counter.most_common(limit)]


def top_tags(papers, limit=20):
    return list(
        papers.exclude(tags__name=None)
        .values('tags__name')
        .annotate(total=Count('id', distinct=True))
        .order_by('-total', 'tags__name')[:limit]
    )


def top_authors(papers, limit=10):
    counter = Counter()
    for authors in papers.values_list('authors', flat=True):
        counter.update(set(split_authors(authors)))
    return [{'name': k, 'total': n} for k, n in counter.most_common(limit)]


def tasks_by_status(tasks):
    from projects.models import Task

    counts = {row['status']: row['total'] for row in tasks.values('status').annotate(total=Count('id'))}
    return [{'status': label, 'key': key, 'total': counts.get(key, 0)} for key, label in Task.STATUS]


def coauthor_graph(papers, max_nodes=60):
    """Nodes are authors, edges join authors who wrote a paper together."""
    paper_counts = Counter()
    pairs = Counter()
    for authors in papers.values_list('authors', flat=True):
        names = sorted(set(split_authors(authors)))
        paper_counts.update(names)
        pairs.update(combinations(names, 2))
    keep = {name for name, _ in paper_counts.most_common(max_nodes)}
    nodes = [{'id': name, 'label': name, 'value': paper_counts[name]} for name in keep]
    edges = [
        {'from': a, 'to': b, 'value': n, 'title': f'{n} joint paper(s)'}
        for (a, b), n in pairs.items()
        if a in keep and b in keep
    ]
    return {'nodes': nodes, 'edges': edges}
