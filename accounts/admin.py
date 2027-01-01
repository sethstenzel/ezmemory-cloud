from django.contrib import admin

from .models import BannedEmail, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "subscription_type", "is_banned", "must_change_password", "reminders_enabled", "created_at")
    list_filter = ("role", "subscription_type", "is_banned", "reminders_enabled")
    search_fields = ("user__username", "user__email")


@admin.register(BannedEmail)
class BannedEmailAdmin(admin.ModelAdmin):
    list_display = ("email", "reason", "created_at")
    search_fields = ("email",)
