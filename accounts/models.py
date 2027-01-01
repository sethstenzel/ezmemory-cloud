from django.conf import settings
from django.db import models
from django.utils import timezone


def default_trial_end():
    """Legacy default kept only because the initial migration references it."""
    return timezone.now() + timezone.timedelta(days=30)


class Profile(models.Model):
    ROLE_USER = "user"
    ROLE_ADMIN = "admin"
    ROLE_CHOICES = [
        (ROLE_USER, "User"),
        (ROLE_ADMIN, "Admin"),
    ]

    SUBSCRIPTION_MONTHLY = "monthly"
    SUBSCRIPTION_YEARLY = "yearly"
    SUBSCRIPTION_LIFETIME = "lifetime"
    SUBSCRIPTION_CHOICES = [
        (SUBSCRIPTION_MONTHLY, "Monthly"),
        (SUBSCRIPTION_YEARLY, "Yearly"),
        (SUBSCRIPTION_LIFETIME, "Lifetime"),
    ]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_USER)
    subscription_type = models.CharField(
        max_length=10,
        choices=SUBSCRIPTION_CHOICES,
        default=SUBSCRIPTION_MONTHLY,
        help_text="Billing plan. The service is currently free; this takes effect once payments launch.",
    )
    is_banned = models.BooleanField(default=False)
    banned_at = models.DateTimeField(null=True, blank=True)
    must_change_password = models.BooleanField(
        default=False, help_text="User is forced to set a new password before using the app."
    )
    reminders_enabled = models.BooleanField(default=False, help_text="Send daily due-card push reminders.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} profile"

    @property
    def is_admin(self):
        return self.role == self.ROLE_ADMIN or self.user.is_superuser


class BannedEmail(models.Model):
    """Emails that may not be used to sign up (or sign back in). Stored lowercase."""

    email = models.EmailField(unique=True)
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @classmethod
    def is_email_banned(cls, email):
        if not email:
            return False
        return cls.objects.filter(email=email.strip().lower()).exists()


def profile_for(user):
    profile, _ = Profile.objects.get_or_create(user=user)
    return profile
