"""Utilidades centralizadas para construcción de URLs absolutas en ClientBeat."""
from typing import Optional
from urllib.parse import urlencode
from django.conf import settings
from django.urls import reverse

PRODUCTION_DEFAULT_SITE_URL = 'https://clientbeat.cl'


def get_site_url(request=None) -> str:
    """
    Retorna la URL base canónica sin slash final.
    - En producción (DEBUG=False): siempre usa SITE_URL (default https://clientbeat.cl)
      y nunca permite localhost/127.0.0.1 accidental.
    - En desarrollo (DEBUG=True): usa SITE_URL (default http://localhost:8000) o el host del request.
    """
    raw = (
        getattr(settings, 'SITE_URL', None)
        or getattr(settings, 'SITE_DOMAIN', None)
        or ''
    ).strip().rstrip('/')

    if not getattr(settings, 'DEBUG', False):
        if not raw or 'localhost' in raw or '127.0.0.1' in raw:
            return PRODUCTION_DEFAULT_SITE_URL
        return raw

    if raw:
        return raw
    if request is not None:
        try:
            return request.build_absolute_uri('/').rstrip('/')
        except Exception:
            pass
    return 'http://localhost:8000'


def build_site_url(
    view_or_path: str,
    *,
    args=None,
    kwargs=None,
    query: Optional[dict] = None,
    request=None,
) -> str:
    """
    Construye una URL absoluta combinando get_site_url() + reverse() (o path absoluto '/...').
    Evita concatenaciones manuales con localhost.
    """
    base = get_site_url(request=request)
    if view_or_path.startswith('/'):
        path = view_or_path
    else:
        path = reverse(view_or_path, args=args, kwargs=kwargs)

    url = f'{base}{path}'
    if query:
        qs = urlencode({k: v for k, v in query.items() if v is not None})
        if qs:
            sep = '&' if '?' in url else '?'
            url = f'{url}{sep}{qs}'
    return url
