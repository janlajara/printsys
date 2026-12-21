"""Shared helpers for progressively enhanced admin pages."""

from functools import wraps
from urllib.parse import urlencode

from django.contrib import admin
from django.http import HttpResponse
from django.urls import reverse


def reactive_admin_view(view):
    """Apply normal admin protection, including full-page login for HTMX requests."""
    protected = admin.site.admin_view(view)

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if request.headers.get("HX-Request") == "true" and not admin.site.has_permission(request):
            # A normal redirect would insert the login page into the report panel.
            response = HttpResponse()
            response["HX-Redirect"] = reverse("admin:login") + "?" + urlencode({"next": request.get_full_path()})
            response["Cache-Control"] = "no-store"
            return response
        return protected(request, *args, **kwargs)

    return wrapped
