import uuid
from pathlib import Path

from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


def avatar_upload_to(instance, filename):
    ext = Path(filename).suffix.lower() or '.png'
    return f'avatars/{uuid.uuid4().hex}{ext}'


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    full_name = models.CharField(max_length=120, blank=True)
    institution = models.CharField(max_length=160, blank=True)
    interests = models.CharField(
        max_length=250, blank=True, help_text='Comma-separated, e.g. NLP, computer vision'
    )
    bio = models.TextField(blank=True)
    avatar = models.ImageField(upload_to=avatar_upload_to, blank=True)

    def __str__(self):
        return self.user.username

    @property
    def display_name(self):
        return self.full_name or self.user.get_full_name() or self.user.username

    @property
    def interest_list(self):
        return [i.strip() for i in self.interests.split(',') if i.strip()]

    @property
    def initials(self):
        parts = self.display_name.split()
        letters = ''.join(p[0] for p in parts[:2]) if parts else self.user.username[:2]
        return letters.upper()


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.get_or_create(user=instance)
