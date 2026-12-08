"""JSON endpoints for signing in and out with a Django session.

All unsafe requests need the CSRF token: read the `csrftoken` cookie (set by
GET /api/auth/session) and send it in the `X-CSRFToken` header.
"""

import json

from django.contrib.auth import authenticate, login, logout
from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from stores.access import not_signed_in


def user_data(user):
    return {"username": user.username}


@require_GET
@ensure_csrf_cookie
def session_view(request):
    """Return the signed-in account, or 401. Always sets the CSRF cookie."""
    if not request.user.is_authenticated:
        return not_signed_in()
    return JsonResponse({"user": user_data(request.user)})


@require_POST
def login_view(request):
    try:
        body = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError):
        body = None
    if not isinstance(body, dict):
        return JsonResponse({"detail": "Send a JSON object."}, status=400)

    username = body.get("username")
    password = body.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return JsonResponse(
            {"detail": "Enter a username and a password."}, status=400
        )

    user = authenticate(request, username=username, password=password)
    if user is None:
        return JsonResponse(
            {"detail": "The username or password is incorrect."}, status=401
        )

    login(request, user)
    return JsonResponse({"user": user_data(user)})


@require_POST
def logout_view(request):
    logout(request)
    return HttpResponse(status=204)
