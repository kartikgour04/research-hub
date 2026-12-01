"""Access control for project views.

Every project view calls :func:`get_membership` first, so a user who is not a
member gets a 404 and never learns the project exists.
"""
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404

from .models import Membership


def get_membership(request, project_id):
    return get_object_or_404(
        Membership.objects.select_related('project', 'project__owner'),
        project_id=project_id,
        user=request.user,
    )


def require_owner(membership):
    if not membership.is_owner:
        raise PermissionDenied('Only the project owner can do this.')


def require_editor(membership):
    """Owners and members may change papers and tasks; reviewers may not."""
    if not membership.can_edit:
        raise PermissionDenied('Reviewers can read and comment but cannot make changes.')
