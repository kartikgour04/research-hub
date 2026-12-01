from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from papers.models import Paper

from .models import Comment, Membership, Notification, Project, ProjectPaper, Task


class ProjectAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user('owner', password='pass12345')
        self.member = User.objects.create_user('member', password='pass12345')
        self.reviewer = User.objects.create_user('reviewer', password='pass12345')
        self.outsider = User.objects.create_user('outsider', password='pass12345')
        self.project = Project.objects.create(title='Demo', owner=self.owner)
        Membership.objects.create(project=self.project, user=self.owner, role='owner')
        Membership.objects.create(project=self.project, user=self.member, role='member')
        Membership.objects.create(project=self.project, user=self.reviewer, role='reviewer')
        self.paper = Paper.objects.create(title='Shared paper', authors='A. B', uploaded_by=self.owner, abstract='graphs')
        ProjectPaper.objects.create(project=self.project, paper=self.paper, added_by=self.owner)

    def login(self, user):
        self.client.login(username=user.username, password='pass12345')

    def test_outsider_cannot_open_project(self):
        self.login(self.outsider)
        urls = [
            reverse('project_detail', args=[self.project.id]),
            reverse('task_board', args=[self.project.id]),
            reverse('invite_member', args=[self.project.id]),
            reverse('project_activity', args=[self.project.id]),
            reverse('project_paper', args=[self.project.id, self.paper.id]),
            reverse('paper_detail', args=[self.paper.id]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404, url)
        self.assertNotContains(self.client.get(reverse('project_list')), 'Demo')

    def test_members_see_project_and_shared_paper(self):
        for user in (self.owner, self.member, self.reviewer):
            self.login(user)
            self.assertContains(self.client.get(reverse('project_detail', args=[self.project.id])), 'Shared paper')
            self.assertEqual(self.client.get(reverse('paper_detail', args=[self.paper.id])).status_code, 200)

    def test_create_project_makes_creator_owner(self):
        self.login(self.member)
        response = self.client.post(reverse('project_create'), {'title': 'New', 'description': ''})
        project = Project.objects.get(title='New')
        self.assertRedirects(response, reverse('project_detail', args=[project.id]))
        self.assertEqual(Membership.objects.get(project=project, user=self.member).role, 'owner')

    def test_only_owner_can_invite(self):
        newbie = User.objects.create_user('newbie', email='newbie@example.com', password='pass12345')
        self.login(self.member)
        response = self.client.post(reverse('invite_member', args=[self.project.id]), {'username': 'newbie', 'role': 'member'})
        self.assertEqual(response.status_code, 403)
        self.login(self.owner)
        self.client.post(reverse('invite_member', args=[self.project.id]), {'username': 'newbie@example.com', 'role': 'reviewer'})
        self.assertEqual(Membership.objects.get(project=self.project, user=newbie).role, 'reviewer')
        self.assertTrue(Notification.objects.filter(user=newbie, message__contains='added you').exists())
        # No duplicates
        response = self.client.post(reverse('invite_member', args=[self.project.id]), {'username': 'newbie', 'role': 'member'})
        self.assertContains(response, 'already in this project')

    def test_owner_can_remove_member_but_not_self(self):
        self.login(self.owner)
        m = Membership.objects.get(project=self.project, user=self.member)
        self.client.post(reverse('member_remove', args=[self.project.id, m.id]))
        self.assertFalse(Membership.objects.filter(pk=m.pk).exists())
        own = Membership.objects.get(project=self.project, user=self.owner)
        self.client.post(reverse('member_remove', args=[self.project.id, own.id]))
        self.assertTrue(Membership.objects.filter(pk=own.pk).exists())

    def test_reviewer_cannot_add_or_remove_papers(self):
        mine = Paper.objects.create(title='Reviewer paper', authors='R', uploaded_by=self.reviewer)
        self.login(self.reviewer)
        response = self.client.post(reverse('project_add_paper', args=[self.project.id]), {'paper': mine.id})
        self.assertEqual(response.status_code, 403)
        response = self.client.post(reverse('project_remove_paper', args=[self.project.id, self.paper.id]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(ProjectPaper.objects.filter(project=self.project, paper=self.paper).exists())

    def test_reviewer_cannot_delete_paper(self):
        self.login(self.reviewer)
        self.assertEqual(self.client.post(reverse('paper_delete', args=[self.paper.id])).status_code, 404)
        self.assertTrue(Paper.objects.filter(pk=self.paper.pk).exists())

    def test_member_can_share_own_paper_only(self):
        theirs = Paper.objects.create(title='Outsider paper', authors='O', uploaded_by=self.outsider)
        mine = Paper.objects.create(title='Member paper', authors='M', uploaded_by=self.member)
        self.login(self.member)
        self.client.post(reverse('project_add_paper', args=[self.project.id]), {'paper': theirs.id})
        self.assertFalse(ProjectPaper.objects.filter(paper=theirs).exists())
        self.client.post(reverse('share_paper'), {'project': self.project.id, 'paper': mine.id})
        self.assertTrue(ProjectPaper.objects.filter(project=self.project, paper=mine).exists())

    def test_comment_and_reply(self):
        self.login(self.member)
        url = reverse('project_paper', args=[self.project.id, self.paper.id])
        self.client.post(url, {'text': 'Parent comment'})
        parent = Comment.objects.get(text='Parent comment')
        self.login(self.reviewer)
        self.client.post(url, {'text': 'A reply', 'parent_id': parent.id})
        reply = Comment.objects.get(text='A reply')
        self.assertEqual(reply.parent, parent)
        self.assertTrue(Notification.objects.filter(user=self.member, message__contains='replied').exists())
        response = self.client.get(url)
        thread = response.context['thread']
        self.assertEqual(thread[0].children, [reply])
        self.assertContains(response, 'A reply')

    def test_reply_parent_must_belong_to_same_thread(self):
        other = Paper.objects.create(title='Other', authors='X', uploaded_by=self.owner)
        ProjectPaper.objects.create(project=self.project, paper=other)
        foreign = Comment.objects.create(project=self.project, paper=other, author=self.owner, text='elsewhere')
        self.login(self.member)
        response = self.client.post(reverse('project_paper', args=[self.project.id, self.paper.id]), {'text': 'x', 'parent_id': foreign.id})
        self.assertEqual(response.status_code, 404)

    def test_only_author_or_owner_deletes_comment(self):
        comment = Comment.objects.create(project=self.project, paper=self.paper, author=self.member, text='hi')
        self.login(self.reviewer)
        self.assertEqual(self.client.post(reverse('comment_delete', args=[self.project.id, comment.id])).status_code, 403)
        self.login(self.owner)
        self.client.post(reverse('comment_delete', args=[self.project.id, comment.id]))
        self.assertFalse(Comment.objects.filter(pk=comment.pk).exists())

    def test_move_task_to_done(self):
        task = Task.objects.create(project=self.project, title='Read paper', assignee=self.member)
        self.login(self.member)
        response = self.client.post(reverse('task_move', args=[self.project.id, task.id]), {'status': 'done'}, HTTP_ACCEPT='application/json')
        self.assertEqual(response.json(), {'ok': True, 'status': 'done', 'label': 'Done'})
        task.refresh_from_db()
        self.assertEqual(task.status, 'done')

    def test_create_task_notifies_assignee(self):
        self.login(self.owner)
        self.client.post(reverse('task_board', args=[self.project.id]), {'title': 'Summarise', 'assignee': self.member.id, 'status': 'todo'})
        self.assertTrue(Task.objects.filter(title='Summarise', assignee=self.member).exists())
        self.assertTrue(Notification.objects.filter(user=self.member, message__contains='assigned you').exists())

    def test_task_assignee_must_be_member(self):
        self.login(self.owner)
        response = self.client.post(reverse('task_board', args=[self.project.id]), {'title': 'X', 'assignee': self.outsider.id, 'status': 'todo'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Task.objects.filter(title='X').exists())

    def test_reviewer_cannot_change_tasks(self):
        task = Task.objects.create(project=self.project, title='Read paper')
        self.login(self.reviewer)
        self.assertEqual(self.client.post(reverse('task_move', args=[self.project.id, task.id]), {'status': 'done'}).status_code, 403)
        self.assertEqual(self.client.post(reverse('task_board', args=[self.project.id]), {'title': 'New', 'status': 'todo'}).status_code, 403)
        self.assertEqual(self.client.get(reverse('task_board', args=[self.project.id])).status_code, 200)

    def test_notification_redirect_is_local_only(self):
        note = Notification.objects.create(user=self.member, message='x', url='https://evil.example.com/')
        self.login(self.member)
        response = self.client.get(reverse('notification_open', args=[note.id]))
        self.assertRedirects(response, reverse('notification_list'))
        note.refresh_from_db()
        self.assertTrue(note.is_read)

    def test_owner_deletes_project(self):
        self.login(self.owner)
        self.client.post(reverse('project_delete', args=[self.project.id]))
        self.assertFalse(Project.objects.exists())
        self.assertTrue(Paper.objects.filter(pk=self.paper.pk).exists())

    def test_create_task_with_only_a_title(self):
        self.login(self.owner)
        response = self.client.post(reverse('task_board', args=[self.project.id]), {'title': 'Read the abstract'})
        self.assertRedirects(response, reverse('task_board', args=[self.project.id]))
        task = Task.objects.get(title='Read the abstract')
        self.assertEqual(task.status, Task.TODO)
