"""Shared HTTP helper for the arXiv and CrossRef clients.

Clients raise :class:`DiscoveryError` with a friendly message when the service
cannot be reached, so views never crash when the internet is down.
"""
import time

import requests
from django.conf import settings

USER_AGENT = 'ResearchHub/1.0 (educational Django project)'
# Connection problems are retried once: some networks (proxies, antivirus that
# inspects HTTPS) drop the first handshake and let the next one through.
ATTEMPTS = 2


class DiscoveryError(Exception):
    """A problem talking to an external service, with a message safe to show users."""


def _request(url, headers, **kwargs):
    for attempt in range(ATTEMPTS):
        try:
            return requests.get(url, headers=headers, timeout=settings.EXTERNAL_API_TIMEOUT, **kwargs)
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError):
            if attempt == ATTEMPTS - 1:
                raise
            time.sleep(0.5)


def get(url, **kwargs):
    headers = {'User-Agent': USER_AGENT}
    try:
        response = _request(url, headers, **kwargs)
    except requests.exceptions.SSLError as exc:
        raise DiscoveryError(
            'A secure connection could not be made. If you are behind a company proxy, '
            'set REQUESTS_CA_BUNDLE to its certificate file.'
        ) from exc
    except requests.exceptions.Timeout as exc:
        raise DiscoveryError('The service took too long to answer. Please try again in a moment.') from exc
    except requests.exceptions.RequestException as exc:
        raise DiscoveryError('Could not reach the service. Check your internet connection and try again.') from exc
    return response


def clean(text):
    return ' '.join((text or '').split())
