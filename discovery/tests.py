from unittest import mock

import requests
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from papers.models import Paper

from .arxiv import parse_arxiv, search_arxiv
from .base import DiscoveryError
from .crossref import lookup_doi

ATOM_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/1706.03762v7</id>
    <published>2017-06-12T17:57:34Z</published>
    <title>Attention Is All
      You Need</title>
    <summary>  The dominant sequence transduction models are based on recurrent networks.  </summary>
    <author><name>Ashish Vaswani</name></author>
    <author><name>Noam Shazeer</name></author>
    <arxiv:doi>10.48550/arXiv.1706.03762</arxiv:doi>
    <link title="pdf" href="http://arxiv.org/pdf/1706.03762v7" rel="related" type="application/pdf"/>
    <category term="cs.CL"/>
    <category term="cs.LG"/>
  </entry>
</feed>"""


def fake_response(status=200, content=b'', json_data=None):
    response = mock.Mock(status_code=status, content=content)
    response.json.return_value = json_data
    return response


class ArxivTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('asha', password='pass12345')
        self.client.login(username='asha', password='pass12345')

    def test_parse_feed(self):
        [result] = parse_arxiv(ATOM_SAMPLE)
        self.assertEqual(result['title'], 'Attention Is All You Need')
        self.assertEqual(result['arxiv_id'], '1706.03762')
        self.assertEqual(result['authors'], 'Ashish Vaswani, Noam Shazeer')
        self.assertEqual(result['year'], 2017)
        self.assertEqual(result['categories'], ['cs.CL', 'cs.LG'])
        self.assertEqual(result['url'], 'https://arxiv.org/abs/1706.03762')

    @mock.patch('discovery.base.requests.get')
    def test_query_building(self, get):
        get.return_value = fake_response(content=ATOM_SAMPLE)
        search_arxiv('graph neural networks')
        self.assertEqual(get.call_args.kwargs['params']['search_query'], 'all:graph AND all:neural AND all:networks')
        search_arxiv('1706.03762')
        self.assertEqual(get.call_args.kwargs['params']['id_list'], '1706.03762')

    @mock.patch('discovery.base.time.sleep')
    @mock.patch('discovery.base.requests.get', side_effect=requests.exceptions.ConnectionError)
    def test_no_internet_shows_friendly_error(self, get, _sleep):
        response = self.client.get(reverse('discover'), {'q': 'transformers'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'arXiv search is unavailable right now')
        self.assertContains(response, 'Check your internet connection')
        self.assertEqual(get.call_count, 2)  # retried once

    @mock.patch('discovery.base.time.sleep')
    @mock.patch('discovery.base.requests.get')
    def test_flaky_tls_handshake_is_retried(self, get, _sleep):
        get.side_effect = [requests.exceptions.SSLError('proxy'), fake_response(content=ATOM_SAMPLE)]
        self.assertEqual(len(search_arxiv('attention')), 1)

    @mock.patch('discovery.base.requests.get')
    def test_search_page_lists_results(self, get):
        get.return_value = fake_response(content=ATOM_SAMPLE)
        response = self.client.get(reverse('discover'), {'q': 'attention'})
        self.assertContains(response, 'Attention Is All You Need')
        self.assertContains(response, 'Import')

    def test_import_creates_arxiv_paper_once(self):
        data = {
            'arxiv_id': '1706.03762', 'title': 'Attention Is All You Need', 'authors': 'Ashish Vaswani',
            'abstract': 'Transformers and attention.', 'year': 2017, 'url': 'https://arxiv.org/abs/1706.03762',
            'categories': 'cs.CL, cs.LG', 'next': '/discover/?q=attention',
        }
        response = self.client.post(reverse('import_arxiv'), data)
        self.assertRedirects(response, '/discover/?q=attention', fetch_redirect_response=False)
        paper = Paper.objects.get(uploaded_by=self.user)
        self.assertEqual(paper.source, 'arxiv')
        self.assertEqual(sorted(t.name for t in paper.tags.all()), ['cs.cl', 'cs.lg'])
        self.client.post(reverse('import_arxiv'), data)
        self.assertEqual(Paper.objects.filter(uploaded_by=self.user).count(), 1)

    def test_import_rejects_external_next(self):
        data = {'arxiv_id': '1706.03762', 'title': 'T', 'next': 'https://evil.example.com/'}
        response = self.client.post(reverse('import_arxiv'), data)
        self.assertRedirects(response, reverse('discover'), fetch_redirect_response=False)


class CrossrefTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('asha', password='pass12345')
        self.client.login(username='asha', password='pass12345')

    @mock.patch('discovery.base.requests.get')
    def test_lookup_parses_metadata(self, get):
        get.return_value = fake_response(json_data={'message': {
            'title': ['Deep learning'], 'DOI': '10.1038/nature14539', 'URL': 'https://doi.org/10.1038/nature14539',
            'author': [{'given': 'Yann', 'family': 'LeCun'}, {'given': 'Yoshua', 'family': 'Bengio'}],
            'published-print': {'date-parts': [[2015, 5, 28]]},
            'abstract': '<jats:p>Deep learning allows computational models...</jats:p>',
            'container-title': ['Nature'],
        }})
        data = lookup_doi('https://doi.org/10.1038/nature14539')
        self.assertEqual(data['authors'], 'Yann LeCun, Yoshua Bengio')
        self.assertEqual(data['year'], 2015)
        self.assertEqual(data['abstract'], 'Deep learning allows computational models...')

    def test_invalid_doi(self):
        with self.assertRaises(DiscoveryError):
            lookup_doi('not-a-doi')

    @mock.patch('discovery.base.requests.get')
    def test_doi_view_prefills_form(self, get):
        get.return_value = fake_response(json_data={'message': {'title': ['Deep learning'], 'DOI': '10.1038/nature14539', 'author': []}})
        response = self.client.get(reverse('doi_lookup'), {'doi': '10.1038/nature14539'}, follow=True)
        self.assertContains(response, 'value="Deep learning"')
        self.assertContains(response, 'name="prefill_source" value="crossref"')

    @mock.patch('discovery.base.requests.get', side_effect=requests.exceptions.Timeout)
    def test_doi_timeout_is_friendly(self, _get):
        response = self.client.get(reverse('doi_lookup'), {'doi': '10.1038/nature14539'}, follow=True)
        self.assertContains(response, 'took too long')
