import re

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Profile


class AuthTests(TestCase):
    SIGNUP = {
        'username': 'asha', 'email': 'asha@example.com', 'full_name': 'Asha Verma',
        'institution': 'IIT Delhi', 'password1': 'a-strong-pass-123', 'password2': 'a-strong-pass-123',
    }

    def setUp(self):
        cache.clear()

    def _link(self, message):
        return re.search(r'https?://testserver(/\S+)', message.body).group(1)

    def test_signup_sends_verification_email_and_link_activates(self):
        response = self.client.post(reverse('signup'), self.SIGNUP)
        self.assertRedirects(response, reverse('verification_sent'))
        user = User.objects.get(username='asha')
        self.assertFalse(user.is_active)
        self.assertEqual(user.profile.full_name, 'Asha Verma')
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['asha@example.com'])
        self.assertIn('text/html', mail.outbox[0].alternatives[0][1])

        link = self._link(mail.outbox[0])
        response = self.client.get(link)
        self.assertRedirects(response, reverse('dashboard'))
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)
        # The link only works once.
        self.client.post(reverse('logout'))
        self.assertRedirects(self.client.get(link), reverse('login'))

    def test_bad_verification_link(self):
        response = self.client.get(reverse('verify_email', args=['MQ', 'bad-token']))
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'link doesn', status_code=400)

    def test_unverified_user_cannot_log_in_and_can_resend(self):
        self.client.post(reverse('signup'), self.SIGNUP)
        response = self.client.post(reverse('login'), {'username': 'asha', 'password': 'a-strong-pass-123'})
        self.assertContains(response, 'Please confirm your email first')
        self.assertContains(response, 'Resend confirmation email')
        self.assertNotIn('_auth_user_id', self.client.session)
        # Wrong password does not reveal that the account exists.
        response = self.client.post(reverse('login'), {'username': 'asha', 'password': 'nope'})
        self.assertNotContains(response, 'confirm your email')

        mail.outbox.clear()
        self.client.post(reverse('resend_verification'), {'email': 'ASHA@example.com'})
        self.assertEqual(len(mail.outbox), 1)
        self.client.post(reverse('resend_verification'), {'email': 'asha@example.com'})
        self.assertEqual(len(mail.outbox), 1)  # throttled for a minute
        self.client.post(reverse('resend_verification'), {'email': 'nobody@example.com'})
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(REQUIRE_EMAIL_VERIFICATION=False)
    def test_signup_without_verification_logs_in(self):
        response = self.client.post(reverse('signup'), self.SIGNUP)
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.get(username='asha').is_active)

    def test_password_reset_sends_email_with_working_link(self):
        User.objects.create_user('ravi', email='ravi@example.com', password='old-pass-12345')
        response = self.client.post(reverse('password_reset'), {'email': 'ravi@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'))
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.subject, 'Reset your Research Hub password')
        self.assertIn('Choose a new password', message.alternatives[0][0])
        response = self.client.get(self._link(message), follow=True)
        self.assertContains(response, 'new_password1')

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
