from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from papers.models import Paper
from projects.models import Membership, Project, ProjectPaper, Task

from . import services


class IntelligenceTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('asha', password='pass12345')
        self.other = User.objects.create_user('ravi', password='pass12345')

    def add(self, title, abstract, owner=None, **kwargs):
        return Paper.objects.create(title=title, abstract=abstract, authors=kwargs.pop('authors', 'A. B'), uploaded_by=owner or self.user, **kwargs)

    def test_recommendations_with_one_paper_is_empty(self):
        paper = self.add('Lonely paper', 'Only one paper in the library.')
        self.assertEqual(services.similar_papers(paper), [])

    def test_recommendations_rank_related_papers_first(self):
        target = self.add('Attention for translation', 'Transformer attention models for neural machine translation.')
        related = self.add('Neural machine translation', 'Attention alignment improves translation of long sentences.')
        unrelated = self.add('Protein folding', 'Predicting protein structures from amino acid sequences.')
        results = services.similar_papers(target, self.user)
        self.assertEqual(results[0][0], related)
        self.assertNotIn(unrelated, [p for p, _ in results])
        self.assertTrue(all(0 < score <= 1 for _, score in results))

    def test_recommendations_never_leak_private_papers(self):
        target = self.add('Graph attention', 'Graph neural networks with attention over nodes.')
        self.add('Graph attention secrets', 'Graph neural networks with attention over nodes.', owner=self.other)
        self.assertEqual(services.similar_papers(target, self.user), [])

    def test_recommendations_include_project_papers(self):
        target = self.add('Graph attention', 'Graph neural networks with attention over nodes.')
        theirs = self.add('Graph convolution', 'Graph neural networks with convolution over nodes.', owner=self.other)
        project = Project.objects.create(title='P', owner=self.other)
        Membership.objects.create(project=project, user=self.other, role='owner')
        Membership.objects.create(project=project, user=self.user, role='member')
        ProjectPaper.objects.create(project=project, paper=theirs)
        self.assertEqual([p for p, _ in services.similar_papers(target, self.user)], [theirs])

    def test_blank_abstracts_do_not_crash(self):
        a = self.add('a', '')
        self.add('b', '')
        self.assertEqual(services.similar_papers(a), [])
        self.assertEqual(services.extract_keywords(a), [])

    def test_extract_keywords(self):
        self.add('Image classification', 'Convolutional networks for image classification on large datasets.')
        paper = self.add('Graph attention networks', 'Attention over graph nodes lets graph networks weigh neighbours. Graph attention.')
        keywords = services.extract_keywords(paper)
        self.assertIn('graph', keywords[:2])
        self.assertLessEqual(len(keywords), 5)

    def test_similarity_check(self):
        paper = self.add('Diffusion models', 'Denoising diffusion probabilistic models generate images.')
        self.add('Graphs', 'Graph neural networks for node classification.')
        results = services.similarity_check('A new denoising diffusion model for image generation', self.user)
        self.assertEqual(results[0][0], paper)
        response = self.client_login_and_post()
        self.assertContains(response, 'Diffusion models')

    def client_login_and_post(self):
        self.client.login(username='asha', password='pass12345')
        return self.client.post(reverse('similarity_check'), {'text': 'denoising diffusion images'})

    def test_analytics(self):
        self.add('P1', 'x', year=2020, keywords='graph, attention', authors='Ada Lovelace, Alan Turing')
        self.add('P2', 'y', year=2020, keywords='graph', authors='Ada Lovelace')
        self.add('P3', 'z', year=2021, keywords='vision', authors='Grace Hopper')
        papers = Paper.objects.filter(uploaded_by=self.user)
        self.assertEqual(services.papers_per_year(papers), [{'year': 2020, 'total': 2}, {'year': 2021, 'total': 1}])
        self.assertEqual(services.top_keywords(papers)[0], {'name': 'graph', 'total': 2})
        self.assertEqual(services.top_authors(papers)[0], {'name': 'Ada Lovelace', 'total': 2})
        graph = services.coauthor_graph(papers)
        self.assertEqual(len(graph['edges']), 1)

    def test_dashboard_renders_with_and_without_data(self):
        self.client.login(username='asha', password='pass12345')
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'Charts appear once')
        self.add('P1', 'graph attention', year=2020, keywords='graph')
        project = Project.objects.create(title='P', owner=self.user)
        Membership.objects.create(project=project, user=self.user, role='owner')
        Task.objects.create(project=project, title='T', status='doing')
        response = self.client.get(reverse('dashboard'))
        self.assertContains(response, 'yearChart')
        tasks = {row['key']: row['total'] for row in response.context['charts']['tasks']}
        self.assertEqual(tasks, {'todo': 0, 'doing': 1, 'done': 0})

    def test_site_scope_is_staff_only(self):
        self.add('Other users paper', 'x', owner=self.other)
        self.client.login(username='asha', password='pass12345')
        self.assertEqual(self.client.get(reverse('dashboard'), {'scope': 'site'}).context['stats']['papers'], 0)
        self.user.is_staff = True
        self.user.save()
        self.assertEqual(self.client.get(reverse('dashboard'), {'scope': 'site'}).context['stats']['papers'], 1)

    def test_network_page(self):
        self.add('P1', 'x', authors='Ada Lovelace, Alan Turing')
        self.client.login(username='asha', password='pass12345')
        self.assertContains(self.client.get(reverse('coauthor_network')), 'graph-data')
