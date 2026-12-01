"""Load sample users, papers, projects, comments and tasks for a demo.

    python manage.py seed_demo            # add demo data (safe to re-run)
    python manage.py seed_demo --reset    # delete the demo users first

The abstracts are short summaries written for this demo, not the papers' own text.
"""
import datetime

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from insights.services import refresh_keywords
from papers.models import Folder, Paper
from projects import events
from projects.models import Comment, Membership, Project, ProjectPaper, Task

DEMO_PASSWORD = 'research-demo-2026'

USERS = {
    'asha': ('Asha Verma', 'IIT Delhi', 'NLP, transformers, machine translation', 'asha@example.com'),
    'ravi': ('Ravi Kumar', 'IISc Bangalore', 'graph learning, optimisation, reinforcement learning', 'ravi@example.com'),
    'meera': ('Meera Iyer', 'AIIMS Delhi', 'medical imaging, segmentation', 'meera@example.com'),
}

# (key, title, authors, year, arxiv id, tags, summary)
PAPERS = [
    ('transformer', 'Attention Is All You Need',
     'Ashish Vaswani, Noam Shazeer, Niki Parmar, Jakob Uszkoreit, Llion Jones, Aidan N. Gomez, Lukasz Kaiser, Illia Polosukhin',
     2017, '1706.03762', ['transformers', 'attention'],
     'Introduces the Transformer, a sequence transduction architecture built entirely on self-attention '
     'instead of recurrence or convolution. Multi-head attention and positional encodings let the encoder '
     'and decoder model long-range dependencies in parallel, improving machine translation quality while '
     'training much faster.'),
    ('bert', 'BERT: Pre-training of Deep Bidirectional Transformers for Language Understanding',
     'Jacob Devlin, Ming-Wei Chang, Kenton Lee, Kristina Toutanova', 2019, '1810.04805', ['transformers', 'pre-training'],
     'Pre-trains a deep bidirectional Transformer encoder with masked language modelling and next sentence '
     'prediction on unlabeled text. Fine-tuning the same pre-trained language model with one extra output '
     'layer gives strong results on question answering, natural language inference and other language '
     'understanding benchmarks.'),
    ('gpt3', 'Language Models are Few-Shot Learners',
     'Tom B. Brown, Benjamin Mann, Nick Ryder, Melanie Subbiah, Jared Kaplan, Dario Amodei, et al.', 2020, '2005.14165',
     ['language models', 'few-shot'],
     'Scales an autoregressive Transformer language model to 175 billion parameters and evaluates it in '
     'few-shot, one-shot and zero-shot settings, where tasks are specified only through text prompts and '
     'demonstrations. Larger language models show strong in-context learning without gradient updates.'),
    ('bahdanau', 'Neural Machine Translation by Jointly Learning to Align and Translate',
     'Dzmitry Bahdanau, Kyunghyun Cho, Yoshua Bengio', 2015, '1409.0473', ['machine translation', 'attention'],
     'Extends the encoder-decoder model for neural machine translation with an attention mechanism that '
     'learns a soft alignment between source and target words, removing the fixed-length context vector '
     'bottleneck and improving translation of long sentences.'),
    ('seq2seq', 'Sequence to Sequence Learning with Neural Networks',
     'Ilya Sutskever, Oriol Vinyals, Quoc V. Le', 2014, '1409.3215', ['machine translation', 'rnn'],
     'Uses a multilayer LSTM encoder to map an input sequence to a fixed vector and a second LSTM decoder '
     'to generate the output sequence. Applied to English to French machine translation, reversing the '
     'source sentence makes optimisation easier.'),
    ('word2vec', 'Efficient Estimation of Word Representations in Vector Space',
     'Tomas Mikolov, Kai Chen, Greg Corrado, Jeffrey Dean', 2013, '1301.3781', ['embeddings'],
     'Proposes the continuous bag-of-words and skip-gram architectures for learning word embeddings from '
     'large text corpora. The vectors capture syntactic and semantic word similarity and support analogy '
     'arithmetic at low training cost.'),
    ('vit', 'An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale',
     'Alexey Dosovitskiy, Lucas Beyer, Alexander Kolesnikov, Dirk Weissenborn, Xiaohua Zhai, Thomas Unterthiner, '
     'Mostafa Dehghani, Matthias Minderer, Georg Heigold, Sylvain Gelly, Jakob Uszkoreit, Neil Houlsby',
     2021, '2010.11929', ['transformers', 'computer vision'],
     'Applies a standard Transformer directly to sequences of image patches for image classification. '
     'When pre-trained on large datasets, the Vision Transformer matches or beats convolutional networks '
     'while needing fewer compute resources to train.'),
    ('resnet', 'Deep Residual Learning for Image Recognition',
     'Kaiming He, Xiangyu Zhang, Shaoqing Ren, Jian Sun', 2016, '1512.03385', ['computer vision', 'cnn'],
     'Reformulates layers as learning residual functions with identity shortcut connections, which makes '
     'very deep convolutional networks easier to optimise. Residual networks with over one hundred layers '
     'achieve top image classification accuracy on ImageNet.'),
    ('gan', 'Generative Adversarial Nets',
     'Ian J. Goodfellow, Jean Pouget-Abadie, Mehdi Mirza, Bing Xu, David Warde-Farley, Sherjil Ozair, Aaron Courville, Yoshua Bengio',
     2014, '1406.2661', ['generative models'],
     'Trains a generative model and a discriminative model together in a minimax game: the generator '
     'learns to produce samples that the discriminator cannot tell apart from real data. No Markov chains '
     'or approximate inference are needed.'),
    ('vae', 'Auto-Encoding Variational Bayes',
     'Diederik P. Kingma, Max Welling', 2014, '1312.6114', ['generative models', 'variational inference'],
     'Introduces a stochastic variational inference algorithm with a reparameterisation trick that yields '
     'a differentiable lower bound, enabling efficient training of the variational autoencoder, a '
     'generative model with continuous latent variables.'),
    ('ddpm', 'Denoising Diffusion Probabilistic Models',
     'Jonathan Ho, Ajay Jain, Pieter Abbeel', 2020, '2006.11239', ['generative models', 'diffusion'],
     'Presents high quality image synthesis with diffusion probabilistic models, which learn to reverse a '
     'gradual noising process. A weighted denoising objective connects diffusion models to score matching '
     'and produces samples competitive with generative adversarial networks.'),
    ('adam', 'Adam: A Method for Stochastic Optimization',
     'Diederik P. Kingma, Jimmy Ba', 2015, '1412.6980', ['optimisation'],
     'Describes Adam, a first-order gradient-based optimisation algorithm that keeps adaptive estimates of '
     'the first and second moments of gradients. It is simple, memory efficient and well suited to '
     'training deep neural networks with noisy or sparse gradients.'),
    ('dropout', 'Dropout: A Simple Way to Prevent Neural Networks from Overfitting',
     'Nitish Srivastava, Geoffrey Hinton, Alex Krizhevsky, Ilya Sutskever, Ruslan Salakhutdinov', 2014, '',
     ['regularisation'],
     'Randomly drops units and their connections during training so that deep neural networks cannot '
     'co-adapt too much. Dropout acts as an efficient way of averaging many thinned networks and reduces '
     'overfitting in vision, speech and text tasks.'),
    ('batchnorm', 'Batch Normalization: Accelerating Deep Network Training by Reducing Internal Covariate Shift',
     'Sergey Ioffe, Christian Szegedy', 2015, '1502.03167', ['optimisation', 'regularisation'],
     'Normalises layer inputs over each mini-batch to reduce internal covariate shift. Batch normalisation '
     'allows higher learning rates, makes training of deep networks less sensitive to initialisation and '
     'also acts as a regulariser.'),
    ('lstm', 'Long Short-Term Memory',
     'Sepp Hochreiter, Jurgen Schmidhuber', 1997, '', ['rnn'],
     'Introduces the LSTM recurrent neural network with gated memory cells that keep error flow constant, '
     'solving the vanishing gradient problem and allowing networks to learn dependencies over long time '
     'lags in sequences.'),
    ('gcn', 'Semi-Supervised Classification with Graph Convolutional Networks',
     'Thomas N. Kipf, Max Welling', 2017, '1609.02907', ['graph neural networks'],
     'Proposes a scalable graph convolutional network based on a first-order approximation of spectral '
     'graph convolutions. The model learns node representations from graph structure and features for '
     'semi-supervised node classification on citation networks.'),
    ('gat', 'Graph Attention Networks',
     'Petar Velickovic, Guillem Cucurull, Arantxa Casanova, Adriana Romero, Pietro Lio, Yoshua Bengio', 2018, '1710.10903',
     ['graph neural networks', 'attention'],
     'Introduces graph attention networks, which use masked self-attention layers so each node attends '
     'over its neighbourhood with learned weights. The approach handles inductive node classification '
     'without costly matrix operations or knowing the graph structure upfront.'),
    ('dqn', 'Playing Atari with Deep Reinforcement Learning',
     'Volodymyr Mnih, Koray Kavukcuoglu, David Silver, Alex Graves, Ioannis Antonoglou, Daan Wierstra, Martin Riedmiller',
     2013, '1312.5602', ['reinforcement learning'],
     'Learns control policies directly from raw pixels with a convolutional network trained by a variant '
     'of Q-learning and experience replay. The deep Q-network plays several Atari games, surpassing a '
     'human expert on some.'),
    ('unet', 'U-Net: Convolutional Networks for Biomedical Image Segmentation',
     'Olaf Ronneberger, Philipp Fischer, Thomas Brox', 2015, '1505.04597', ['medical imaging', 'segmentation', 'cnn'],
     'Presents a convolutional network with a contracting path and a symmetric expanding path for precise '
     'biomedical image segmentation. Strong data augmentation lets U-Net train end to end from very few '
     'annotated microscopy images.'),
    ('alexnet', 'ImageNet Classification with Deep Convolutional Neural Networks',
     'Alex Krizhevsky, Ilya Sutskever, Geoffrey E. Hinton', 2012, '', ['computer vision', 'cnn'],
     'Trains a large deep convolutional neural network on ImageNet using ReLU activations, GPU training '
     'and dropout, cutting the image classification error rate far below previous methods.'),
]

LIBRARIES = {
    'asha': ['transformer', 'bert', 'gpt3', 'bahdanau', 'seq2seq', 'word2vec', 'vit', 'resnet', 'gan', 'vae', 'ddpm', 'lstm'],
    'ravi': ['adam', 'dropout', 'batchnorm', 'gcn', 'gat', 'dqn', 'transformer', 'lstm'],
    'meera': ['unet', 'resnet', 'alexnet', 'vit'],
}


class Command(BaseCommand):
    help = 'Create demo users (asha, ravi, meera, admin), papers, projects, comments and tasks.'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Delete existing demo users first.')

    @transaction.atomic
    def handle(self, *args, **options):
        if options['reset']:
            User.objects.filter(username__in=[*USERS, 'admin']).delete()
            self.stdout.write('Removed existing demo users and their data.')

        users = {}
        for username, (name, institution, interests, email) in USERS.items():
            user, created = User.objects.get_or_create(username=username, defaults={'email': email})
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            profile = user.profile
            profile.full_name, profile.institution, profile.interests = name, institution, interests
            profile.save()
            users[username] = user

        admin, created = User.objects.get_or_create(
            username='admin', defaults={'email': 'admin@example.com', 'is_staff': True, 'is_superuser': True}
        )
        if created:
            admin.set_password(DEMO_PASSWORD)
            admin.save()
            admin.profile.full_name = 'Site Admin'
            admin.profile.save()

        if Project.objects.filter(owner=users['asha'], title='Transformer Literature Review').exists():
            self.stdout.write(self.style.WARNING('Demo data already loaded. Use --reset to rebuild it.'))
            return

        catalogue = {p[0]: p for p in PAPERS}
        papers = {}
        base_time = timezone.now() - datetime.timedelta(days=30)
        for username, keys in LIBRARIES.items():
            for i, key in enumerate(keys):
                _, title, authors, year, arxiv_id, tags, summary = catalogue[key]
                paper = Paper.objects.create(
                    title=title, authors=authors, year=year, abstract=summary, arxiv_id=arxiv_id,
                    url=f'https://arxiv.org/abs/{arxiv_id}' if arxiv_id else '',
                    source='seed', uploaded_by=users[username],
                )
                Paper.objects.filter(pk=paper.pk).update(created_at=base_time + datetime.timedelta(days=i * 2))
                paper.set_tags(tags)
                papers[(username, key)] = paper
        for paper in papers.values():
            refresh_keywords(paper)

        asha, ravi, meera = users['asha'], users['ravi'], users['meera']
        thesis = Folder.objects.create(name='Thesis - Chapter 2', owner=asha)
        thesis.papers.add(*[papers[('asha', k)] for k in ('transformer', 'bert', 'gpt3', 'bahdanau', 'vit')])
        generative = Folder.objects.create(name='Generative models', owner=asha)
        generative.papers.add(*[papers[('asha', k)] for k in ('gan', 'vae', 'ddpm')])
        Folder.objects.create(name='Graph learning', owner=ravi).papers.add(papers[('ravi', 'gcn')], papers[('ravi', 'gat')])

        # Project 1: Asha owns it, Ravi is a member.
        review = self._project(asha, 'Transformer Literature Review',
                               'Survey of attention-based models for our NLP course project: what to read, '
                               'who summarises what, and the draft of the related-work section.')
        self._add_member(review, asha, ravi, Membership.MEMBER)
        for key in ('transformer', 'bert', 'gpt3', 'bahdanau', 'vit'):
            self._share(review, asha, papers[('asha', key)])
        self._share(review, ravi, papers[('ravi', 'gat')])

        root = self._comment(review, papers[('asha', 'transformer')], asha,
                             'Section 3.2 on multi-head attention is the core of our review. Can someone '
                             'summarise why scaled dot-product attention divides by sqrt(d_k)?')
        reply = self._comment(review, papers[('asha', 'transformer')], ravi,
                              'Without the scaling the dot products grow with dimension and push softmax into '
                              'regions with tiny gradients. I will add a short note with the derivation.', parent=root)
        self._comment(review, papers[('asha', 'transformer')], asha, 'Perfect, thanks! Link it in the summary task.', parent=reply)
        self._comment(review, papers[('asha', 'bert')], ravi,
                      'For the comparison table: BERT is encoder-only, GPT-3 is decoder-only. Worth a column.')

        today = timezone.localdate()
        self._task(review, asha, 'Summarise the attention mechanism papers', asha, Task.DOING, today + datetime.timedelta(days=3))
        self._task(review, asha, 'Compare BERT and GPT-3 evaluation setups', ravi, Task.TODO, today + datetime.timedelta(days=7))
        self._task(review, ravi, 'Collect benchmark datasets (GLUE, WMT14)', ravi, Task.DONE, today - datetime.timedelta(days=2))
        self._task(review, asha, 'Draft the related-work section', asha, Task.TODO, today + datetime.timedelta(days=14))
        self._task(review, asha, 'Book a meeting with our mentor', None, Task.TODO, today - datetime.timedelta(days=1))

        # Project 2: Ravi owns it, Asha reviews.
        graphs = self._project(ravi, 'Graph Learning Survey', 'Reading group on graph neural networks and their optimisation.')
        self._add_member(graphs, ravi, asha, Membership.REVIEWER)
        for key in ('gcn', 'gat', 'adam'):
            self._share(graphs, ravi, papers[('ravi', key)])
        self._comment(graphs, papers[('ravi', 'gat')], asha, 'Reviewer note: please compare against GCN on the same citation datasets.')
        self._task(graphs, ravi, 'Reproduce GCN results on Cora', ravi, Task.DOING, today + datetime.timedelta(days=5))
        self._task(graphs, ravi, 'Write up attention vs. convolution on graphs', ravi, Task.TODO, None)

        # Project 3: Meera's private project; Asha and Ravi must not see it.
        imaging = self._project(meera, 'Medical Imaging Reading Group', 'Segmentation models for radiology scans.')
        self._share(imaging, meera, papers[('meera', 'unet')])
        self._task(imaging, meera, 'Annotate 50 CT slices', meera, Task.TODO, today + datetime.timedelta(days=10))

        self.stdout.write(self.style.SUCCESS(
            f'Demo data ready: {len(papers)} papers, 3 projects. '
            f'Log in as asha, ravi, meera or admin (password: see DEMO_PASSWORD in {__name__}).'
        ))

    # --- helpers --------------------------------------------------------------

    def _project(self, owner, title, description):
        project = Project.objects.create(title=title, description=description, owner=owner)
        Membership.objects.create(project=project, user=owner, role=Membership.OWNER)
        events.log(project, owner, 'created the project', project.get_absolute_url())
        return project

    def _add_member(self, project, owner, user, role):
        Membership.objects.create(project=project, user=user, role=role)
        events.log(project, owner, f'added {user.profile.display_name} as {role}')
        events.notify(user, f'{owner.profile.display_name} added you to "{project.title}" as {role}.',
                      project.get_absolute_url(), actor=owner)

    def _share(self, project, user, paper):
        ProjectPaper.objects.create(project=project, paper=paper, added_by=user)
        events.log(project, user, f'shared the paper "{paper.title}"', f'/projects/{project.pk}/papers/{paper.pk}/')

    def _comment(self, project, paper, author, text, parent=None):
        comment = Comment.objects.create(project=project, paper=paper, author=author, text=text, parent=parent)
        url = f'/projects/{project.pk}/papers/{paper.pk}/#comment-{comment.pk}'
        events.log(project, author, f'{"replied" if parent else "commented"} on "{paper.title}"', url)
        if parent:
            events.notify(parent.author, f'{author.profile.display_name} replied to your comment on "{paper.title}".', url, actor=author)
        return comment

    def _task(self, project, creator, title, assignee, status, due):
        task = Task.objects.create(project=project, title=title, assignee=assignee, status=status, due_date=due, created_by=creator)
        url = f'/projects/{project.pk}/tasks/'
        events.log(project, creator, f'created the task "{title}"', url)
        if assignee:
            events.notify(assignee, f'{creator.profile.display_name} assigned you "{title}" in {project.title}.', url, actor=creator)
        return task
