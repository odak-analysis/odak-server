"""Small helpers that keep every API answer JSON."""

from functools import wraps

from django.http import JsonResponse
from django.utils.cache import add_never_cache_headers


def allow_methods(*methods):
    """Like require_http_methods, but answer 405 with a JSON detail."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.method not in methods:
                response = JsonResponse(
                    {"detail": f"Use {' or '.join(methods)} for this endpoint."},
                    status=405,
                )
                response["Allow"] = ", ".join(methods)
                return response
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def private(view):
    """Store data belongs to one account: no browser or proxy may cache it."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        response = view(request, *args, **kwargs)
        add_never_cache_headers(response)
        return response

    return wrapper
