"""Helpers that record project activity and send in-app notifications."""
from .models import Activity, Notification


def log(project, actor, verb, url=''):
    return Activity.objects.create(project=project, actor=actor, verb=verb[:255], url=url)


def notify(user, message, url='', actor=None):
    """Create a notification, skipping the person who caused it."""
    if user is None or (actor is not None and user.pk == actor.pk):
        return None
    return Notification.objects.create(user=user, message=message[:255], url=url)
