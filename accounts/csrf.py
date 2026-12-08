"""CSRF failures answer API requests with JSON, like every other API error."""

from django.http import JsonResponse
from django.views.csrf import csrf_failure as html_csrf_failure

CSRF_FAILED = {
    "detail": "CSRF check failed. Call GET /api/auth/session and send the "
    "csrftoken cookie value in the X-CSRFToken header."
}


def csrf_failure(request, reason=""):
    if request.path.startswith("/api/"):
        return JsonResponse(CSRF_FAILED, status=403)
    return html_csrf_failure(request, reason)
