import json
import logging

from django.conf import settings
from django.http import HttpResponse, JsonResponse

from sales.i18n import normalize, tr

logger = logging.getLogger(__name__)

CORS_HEADERS = 'Authorization, X-Customer-Authorization, X-Kintana-Channel, X-Iguana-Locale, Content-Type, Accept'


class TranslateErrorsMiddleware:
    """API errors are written in English, and the site's account and membership screens show them as they arrive.

    The site sends the page language as `X-Iguana-Locale`, so a JSON `{"error": ...}` answer is translated here, in
    one place, instead of in every view. Unknown messages pass through unchanged.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        lang = normalize(request.headers.get('X-Iguana-Locale'))
        if lang == 'en' or response.status_code < 400 or not response.get('Content-Type', '').startswith('application/json'):
            return response
        try:
            data = json.loads(response.content)
        except ValueError:
            return response
        if isinstance(data, dict) and isinstance(data.get('error'), str):
            translated = tr(lang, data['error'])
            if translated != data['error']:
                data['error'] = translated
                response.content = json.dumps(data)
                response['Content-Length'] = str(len(response.content))
        return response


class DropQuotedAgentPostsMiddleware:
    """A bot posts our forms through Tor with its User-Agent wrapped in literal quotes, which no browser sends.

    From 18 Nov 2026 it asked for sign-in emails to strangers (an SMS gateway among them), joined them to the
    newsletter and filled the contact and /menu/ forms: our mail to people who never asked, which costs sender
    reputation, and a stranger confused by a sign-in link they did not request. Its API posts get a plain success
    and do nothing, so it has no error to adapt to.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == 'POST' and request.path.startswith('/api/') and request.headers.get('User-Agent', '').startswith('"'):
            logger.warning('dropped a quoted-User-Agent post to %s', request.path)
            return JsonResponse({'success': True})
        return self.get_response(request)


class CorsMiddleware:
    """The Astro site calls the API from the browser (sign-in, membership, forms), so allow its origins."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        is_api = request.path.startswith(('/api/', '/_t/'))
        origin = request.headers.get('Origin', '').rstrip('/')
        allowed = is_api and (origin in settings.SITE_URLS or (settings.DEBUG and origin.startswith(('http://localhost', 'http://127.0.0.1'))))

        if is_api and request.method == 'OPTIONS':
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if allowed:
            response['Access-Control-Allow-Origin'] = origin
            response['Access-Control-Allow-Headers'] = CORS_HEADERS
            response['Access-Control-Allow-Methods'] = 'GET, POST, PATCH, OPTIONS'
            response['Access-Control-Max-Age'] = '600'
            response['Vary'] = 'Origin'
        elif request.path.startswith('/api/ingest/'):
            response['Access-Control-Allow-Origin'] = '*'
            response['Access-Control-Allow-Headers'] = 'Content-Type'
        return response
