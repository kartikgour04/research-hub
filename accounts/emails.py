"""Account emails: the signup verification link."""
import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

logger = logging.getLogger(__name__)


def verification_link(request, user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return request.build_absolute_uri(reverse('verify_email', args=[uid, token]))


def send_verification_email(request, user):
    """Email the user a link that activates their account. Returns True if it was sent."""
    context = {
        'user': user,
        'name': user.profile.display_name if hasattr(user, 'profile') else user.username,
        'link': verification_link(request, user),
        'hours': settings.PASSWORD_RESET_TIMEOUT // 3600,
    }
    context.update(
        heading='Confirm your email',
        intro='Thanks for signing up! Click the button below to confirm this is your email '
        'address and activate your account.',
        button='Confirm my email',
        footer=f'This link works for {context["hours"]} hours. If you did not create an account, '
        'you can ignore this email.',
    )
    message = EmailMultiAlternatives(
        subject='Confirm your email for Research Hub',
        body=render_to_string('emails/verify_email.txt', context),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[user.email],
    )
    message.attach_alternative(render_to_string('emails/verify_email.html', context), 'text/html')
    try:
        message.send()
    except Exception:  # SMTP errors, bad credentials, no internet…
        logger.exception('Could not send the verification email to user %s', user.pk)
        return False
    return True
