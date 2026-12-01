import shutil
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Paper, split_authors

MEDIA = tempfile.mkdtemp()
FAKE_PDF = b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF'


@override_settings(MEDIA_ROOT=MEDIA)
class PaperTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.user = User.objects.create_user('asha', password='pass12345')
        self.other = User.objects.create_user('ravi', password='pass12345')
        self.client.login(username='asha', password='pass12345')

    def make(self, title, owner=None, **kwargs):
        return Paper.objects.create(title=title, authors=kwargs.pop('authors', 'A. Author'), uploaded_by=owner or self.user, **kwargs)

    def test_add_paper_with_pdf(self):
        pdf = SimpleUploadedFile('paper.pdf', FAKE_PDF, content_type='application/pdf')
        response = self.client.post(reverse('paper_add'), {
            'title': 'Attention Is All You Need', 'authors': 'Ashish Vaswani, Noam Shazeer',
            'year': 2017, 'abstract': 'The Transformer uses self attention for machine translation.',
            'tags_text': 'Transformers, attention', 'pdf': pdf,
        })
        paper = Paper.objects.get(title='Attention Is All You Need')
        self.assertRedirects(response, paper.get_absolute_url())
        self.assertTrue(paper.pdf.name.startswith('papers/') and paper.pdf.name.endswith('.pdf'))
        self.assertEqual(paper.source, 'upload')
        self.assertEqual(sorted(t.name for t in paper.tags.all()), ['attention', 'transformers'])
        self.assertContains(self.client.get(reverse('paper_list')), 'Attention Is All You Need')
        # The owner can download the PDF, an outsider cannot.
        self.assertEqual(self.client.get(reverse('paper_pdf', args=[paper.pk])).status_code, 200)
        self.client.login(username='ravi', password='pass12345')
        self.assertEqual(self.client.get(reverse('paper_pdf', args=[paper.pk])).status_code, 404)

    def test_rejects_non_pdf_upload(self):
        fake = SimpleUploadedFile('notes.pdf', b'just text', content_type='application/pdf')
        response = self.client.post(reverse('paper_add'), {'title': 'X', 'authors': 'Y', 'pdf': fake})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'does not look like a valid PDF')
        exe = SimpleUploadedFile('virus.exe', b'MZ', content_type='application/octet-stream')
        response = self.client.post(reverse('paper_add'), {'title': 'X', 'authors': 'Y', 'pdf': exe})
        self.assertContains(response, 'Only .pdf files')
        self.assertFalse(Paper.objects.exists())

    @override_settings(MAX_UPLOAD_SIZE=10)
    def test_rejects_large_pdf(self):
        pdf = SimpleUploadedFile('big.pdf', FAKE_PDF, content_type='application/pdf')
        response = self.client.post(reverse('paper_add'), {'title': 'X', 'authors': 'Y', 'pdf': pdf})
        self.assertContains(response, 'MB or smaller')

    def test_search_by_title_word(self):
        self.make('Graph Attention Networks')
        self.make('Deep Residual Learning')
        self.make('Graph secrets', owner=self.other)  # another user's paper must not show
        response = self.client.get(reverse('paper_list'), {'q': 'graph'})
        self.assertContains(response, 'Graph Attention Networks')
        self.assertNotContains(response, 'Deep Residual Learning')
        self.assertNotContains(response, 'Graph secrets')

    def test_filter_by_tag(self):
        self.make('Old paper', year=1997)
        b = self.make('New paper', year=2020)
        b.set_tags(['nlp'])
        self.assertEqual(list(self.client.get(reverse('paper_list'), {'tag': 'nlp'}).context['papers']), [b])

    def test_search_matches_every_word_in_any_field(self):
        a = self.make('Graph Attention Networks', authors='Petar Velickovic')
        a.set_tags(['gnn'])
        self.make('Graph Convolution', authors='Thomas Kipf')
        papers = self.client.get(reverse('paper_list'), {'q': 'graph velickovic'}).context['papers']
        self.assertEqual(list(papers), [a])
        self.assertEqual(list(self.client.get(reverse('paper_list'), {'q': 'GNN'}).context['papers']), [a])

    def test_cannot_edit_or_delete_others_papers(self):
        theirs = self.make('Not yours', owner=self.other)
        self.assertEqual(self.client.get(reverse('paper_edit', args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('paper_delete', args=[theirs.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse('paper_detail', args=[theirs.pk])).status_code, 404)
        self.assertTrue(Paper.objects.filter(pk=theirs.pk).exists())

    def test_delete_own_paper(self):
        mine = self.make('Mine')
        response = self.client.post(reverse('paper_delete', args=[mine.pk]))
        self.assertRedirects(response, reverse('paper_list'))
        self.assertFalse(Paper.objects.filter(pk=mine.pk).exists())


class AuthorTests(TestCase):
    def test_split_authors(self):
        self.assertEqual(split_authors('A. Smith, B. Jones and C. Lee; D. Ray, et al.'), ['A. Smith', 'B. Jones', 'C. Lee', 'D. Ray'])
        self.assertEqual(split_authors('Alexander Anderson'), ['Alexander Anderson'])
