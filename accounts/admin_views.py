"""In-app administration portal (/manage/) for the admin role.

Distinct from the Django admin: these pages are the product's own account
management UI — edit accounts, change billing plans, ban users, and force
password changes.
"""

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import BannedEmail, Profile, profile_for


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(request, *args, **kwargs):
        if not profile_for(request.user).is_admin:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapped


@admin_required
def user_list(request):
    query = request.GET.get("q", "").strip()
    users = User.objects.select_related("profile").order_by("-date_joined")
    if query:
        users = users.filter(Q(username__icontains=query) | Q(email__icontains=query))
    return render(request, "accounts/admin/user_list.html", {"users": users[:200], "query": query})


@admin_required
def user_detail(request, pk):
    account = get_object_or_404(User, pk=pk)
    return render(
        request,
        "accounts/admin/user_detail.html",
        {
            "account": account,
            "account_profile": profile_for(account),
            "subscription_choices": Profile.SUBSCRIPTION_CHOICES,
            "role_choices": Profile.ROLE_CHOICES,
        },
    )


@admin_required
@require_POST
def user_update(request, pk):
    account = get_object_or_404(User, pk=pk)
    profile = profile_for(account)

    email = request.POST.get("email", "").strip().lower()
    if email and User.objects.filter(email__iexact=email).exclude(pk=account.pk).exists():
        messages.error(request, "Another account already uses that email.")
        return redirect("manage_user_detail", pk=pk)

    role = request.POST.get("role")
    if role in dict(Profile.ROLE_CHOICES):
        if account == request.user and role != Profile.ROLE_ADMIN and not request.user.is_superuser:
            messages.error(request, "You can't remove your own admin role.")
            return redirect("manage_user_detail", pk=pk)
        profile.role = role

    subscription = request.POST.get("subscription_type")
    if subscription in dict(Profile.SUBSCRIPTION_CHOICES):
        profile.subscription_type = subscription

    account.email = email
    account.save(update_fields=["email"])
    profile.save(update_fields=["subscription_type", "role"])
    messages.success(request, f"Account “{account.username}” updated.")
    return redirect("manage_user_detail", pk=pk)


@admin_required
@require_POST
def user_ban(request, pk):
    account = get_object_or_404(User, pk=pk)
    if account == request.user:
        messages.error(request, "You can't ban your own account.")
        return redirect("manage_user_detail", pk=pk)
    profile = profile_for(account)
    profile.is_banned = True
    profile.banned_at = timezone.now()
    profile.save(update_fields=["is_banned", "banned_at"])
    account.is_active = False
    account.save(update_fields=["is_active"])
    if account.email:
        BannedEmail.objects.get_or_create(
            email=account.email.strip().lower(),
            defaults={"reason": f"Banned with account “{account.username}”"},
        )
    messages.success(request, f"Account “{account.username}” banned. Their email can no longer register.")
    return redirect("manage_user_detail", pk=pk)


@admin_required
@require_POST
def user_unban(request, pk):
    account = get_object_or_404(User, pk=pk)
    profile = profile_for(account)
    profile.is_banned = False
    profile.banned_at = None
    profile.save(update_fields=["is_banned", "banned_at"])
    account.is_active = True
    account.save(update_fields=["is_active"])
    if account.email:
        BannedEmail.objects.filter(email=account.email.strip().lower()).delete()
    messages.success(request, f"Account “{account.username}” unbanned.")
    return redirect("manage_user_detail", pk=pk)


@admin_required
@require_POST
def user_force_password(request, pk):
    account = get_object_or_404(User, pk=pk)
    profile = profile_for(account)
    profile.must_change_password = request.POST.get("enabled") == "1"
    profile.save(update_fields=["must_change_password"])
    if profile.must_change_password:
        messages.success(request, f"“{account.username}” must set a new password on their next visit.")
    else:
        messages.success(request, f"Password change requirement removed for “{account.username}”.")
    return redirect("manage_user_detail", pk=pk)


@admin_required
def banned_emails(request):
    return render(
        request,
        "accounts/admin/banned_emails.html",
        {"banned": BannedEmail.objects.order_by("-created_at")},
    )


@admin_required
@require_POST
def banned_email_add(request):
    email = request.POST.get("email", "").strip().lower()
    if email:
        BannedEmail.objects.get_or_create(email=email, defaults={"reason": request.POST.get("reason", "").strip()})
        messages.success(request, f"{email} can no longer register.")
    return redirect("manage_banned_emails")


@admin_required
@require_POST
def banned_email_remove(request, pk):
    banned = get_object_or_404(BannedEmail, pk=pk)
    banned.delete()
    messages.success(request, f"{banned.email} may register again.")
    return redirect("manage_banned_emails")
