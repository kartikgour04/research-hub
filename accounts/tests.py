from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Profile


class AuthTests(TestCase):
    def test_signup_creates_account_and_profile(self):
        response = self.client.post(reverse('signup'), {
            'username': 'asha',
            'email': 'asha@example.com',
            'full_name': 'Asha Verma',
            'institution': 'IIT Delhi',
            'password1': 'a-strong-pass-123',
            'password2': 'a-strong-pass-123',
        })
        self.assertRedirects(response, reverse('dashboard'))
        user = User.objects.get(username='asha')
        self.assertEqual(user.profile.full_name, 'Asha Verma')
        self.assertEqual(user.profile.institution, 'IIT Delhi')
        # Logged in straight away
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_signup_rejects_duplicate_email(self):
        User.objects.create_user('first', email='same@example.com', password='pass12345')
        response = self.client.post(reverse('signup'), {
            'username': 'second', 'email': 'SAME@example.com',
            'password1': 'a-strong-pass-123', 'password2': 'a-strong-pass-123',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='second').exists())

    def test_login_with_wrong_password_shows_error(self):
        User.objects.create_user('ravi', password='pass12345')
        response = self.client.post(reverse('login'), {'username': 'ravi', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Please enter a correct username and password')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_pages_require_login(self):
        for name in ('dashboard', 'paper_list', 'project_list', 'discover', 'profile'):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse('login'), response.url)

    def test_logout_requires_post_and_logs_out(self):
        User.objects.create_user('ravi', password='pass12345')
        self.client.login(username='ravi', password='pass12345')
        self.client.post(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_profile_update(self):
        user = User.objects.create_user('meera', password='pass12345')
        self.client.login(username='meera', password='pass12345')
        response = self.client.post(reverse('profile'), {
            'email': 'meera@example.com', 'full_name': 'Meera Iyer', 'institution': 'AIIMS',
            'interests': 'medical imaging, segmentation', 'bio': 'Hello',
        })
        self.assertRedirects(response, reverse('profile'))
        profile = Profile.objects.get(user=user)
        self.assertEqual(profile.interest_list, ['medical imaging', 'segmentation'])
        self.assertEqual(User.objects.get(pk=user.pk).email, 'meera@example.com')

    def test_password_reset_page_renders(self):
        self.assertEqual(self.client.get(reverse('password_reset')).status_code, 200)


class SearchAndDashboardTests(TestCase):
    def setUp(self):
        from papers.models import Paper
        from projects.models import Membership, Project, ProjectPaper, Task

        self.me = User.objects.create_user('me', password='pass12345')
        other = User.objects.create_user('other', password='pass12345')
        project = Project.objects.create(title='Plant genomics', owner=other)
        Membership.objects.create(project=project, user=other, role='owner')
        Membership.objects.create(project=project, user=self.me, role='member')
        shared = Paper.objects.create(title='Leaf disease detection', authors='X', uploaded_by=other)
        ProjectPaper.objects.create(project=project, paper=shared, added_by=other)
        Paper.objects.create(title='Leaf secrets', authors='X', uploaded_by=other)  # not shared
        Paper.objects.create(title='My leaf notes', authors='Y', uploaded_by=self.me)
        Task.objects.create(project=project, title='Collect leaf samples')
        self.client.login(username='me', password='pass12345')

    def test_search_finds_papers_projects_and_tasks(self):
        response = self.client.get(reverse('search'), {'q': 'leaf'})
        self.assertContains(response, 'My leaf notes')
        self.assertContains(response, 'Leaf disease detection')
        self.assertContains(response, 'Collect leaf samples')
        self.assertNotContains(response, 'Leaf secrets')
        self.assertContains(self.client.get(reverse('search'), {'q': 'genomics'}), 'Plant genomics')

    def test_dashboard_renders(self):
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
