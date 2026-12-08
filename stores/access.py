"""The access rule shared by every store data endpoint.

* No session: 401.
* A store that does not exist or is not linked to the account: 403. Both cases
  return the same body, so a response never reveals whether a store exists.
"""

from functools import wraps

from django.http import JsonResponse

from .models import Store

NOT_SIGNED_IN = {"detail": "Sign in to continue."}
NO_STORE_ACCESS = {"detail": "You do not have access to this store."}


def not_signed_in():
    return JsonResponse(NOT_SIGNED_IN, status=401)


def login_required_json(view):
    """Answer 401 instead of redirecting to a sign-in page."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return not_signed_in()
        return view(request, *args, **kwargs)

    return wrapper


def store_access_required(view):
    """Resolve the `store_code` URL argument to a linked store.

    The view receives the store as `store` instead of `store_code`.
    """

    @wraps(view)
    def wrapper(request, store_code, *args, **kwargs):
        if not request.user.is_authenticated:
            return not_signed_in()
        store = Store.objects.filter(
            code=store_code, memberships__user=request.user
        ).first()
        if store is None:
            return JsonResponse(NO_STORE_ACCESS, status=403)
        return view(request, *args, store=store, **kwargs)

    return wrapper
