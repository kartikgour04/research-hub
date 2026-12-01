"""Citation export in BibTeX and APA style."""
import re

from .models import split_authors


def _bibtex_key(paper):
    first = split_authors(paper.authors)
    surname = first[0].split()[-1] if first else 'anon'
    word = next((w for w in re.findall(r'[A-Za-z]+', paper.title) if len(w) > 3), 'paper')
    key = f'{surname}{paper.year or ""}{word}'.lower()
    return re.sub(r'[^a-z0-9]', '', key) or f'paper{paper.pk}'


def _escape_bibtex(value):
    return (value or '').replace('\\', '\\\\').replace('{', '\\{').replace('}', '\\}')


def to_bibtex(paper):
    fields = [('title', paper.title), ('author', ' and '.join(split_authors(paper.authors)))]
    if paper.year:
        fields.append(('year', str(paper.year)))
    if paper.doi:
        fields.append(('doi', paper.doi))
    if paper.arxiv_id:
        fields += [('eprint', paper.arxiv_id), ('archivePrefix', 'arXiv')]
    if paper.url:
        fields.append(('url', paper.url))
    body = ',\n'.join(f'  {name} = {{{_escape_bibtex(value)}}}' for name, value in fields if value)
    entry_type = 'misc' if paper.arxiv_id and not paper.doi else 'article'
    return f'@{entry_type}{{{_bibtex_key(paper)},\n{body}\n}}'


def _apa_name(name):
    parts = name.replace('.', '. ').split()
    if len(parts) == 1:
        return parts[0]
    surname = parts[-1]
    initials = ' '.join(f'{p[0]}.' for p in parts[:-1] if p and p[0].isalpha())
    return f'{surname}, {initials}'.strip(', ')


def to_apa(paper):
    names = [_apa_name(n) for n in split_authors(paper.authors)]
    if not names:
        authors = ''
    elif len(names) == 1:
        authors = names[0]
    elif len(names) <= 20:
        authors = ', '.join(names[:-1]) + ', & ' + names[-1]
    else:
        authors = ', '.join(names[:19]) + ', ... ' + names[-1]
    year = f'({paper.year})' if paper.year else '(n.d.)'
    title = paper.title.rstrip('.')
    parts = [f'{authors} {year}.'.strip(), f'{title}.']
    if paper.arxiv_id:
        parts.append(f'arXiv:{paper.arxiv_id}.')
    if paper.doi:
        parts.append(f'https://doi.org/{paper.doi}')
    elif paper.url:
        parts.append(paper.url)
    return ' '.join(parts)


def export(papers, style='bibtex'):
    render = to_apa if style == 'apa' else to_bibtex
    separator = '\n\n' if style != 'apa' else '\n'
    return separator.join(render(p) for p in papers) + '\n'
