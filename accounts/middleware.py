from django.contrib import messages
from django.contrib.auth import logout
from django.shortcuts import redirect

from .models import profile_for

# Paths a user with a forced password change can still reach: the password
# form itself, signing out, and PWA plumbing.
PASSWORD_CHANGE_EXEMPT_PREFIXES = (
    "/settings/password",
    "/login",
    "/logout",
    "/static",
    "/sw.js",
    "/manifest.webmanifest",
)


class AccountAccessMiddleware:
    """Enforce account-level restrictions on every request:

    - Banned accounts are signed out immediately.
    - Accounts flagged with a forced password change are routed to the
      password form until they set a new password.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            profile = profile_for(request.user)
            if profile.is_banned:
                logout(request)
                messages.error(request, "This account has been suspended. Contact support@ezmemory.cloud if you believe this is a mistake.")
                return redirect("login")
            if profile.must_change_password and not request.path.startswith(PASSWORD_CHANGE_EXEMPT_PREFIXES):
                messages.warning(request, "An administrator requires you to set a new password before continuing.")
                return redirect("password_change")
        return self.get_response(request)
