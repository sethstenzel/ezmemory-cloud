from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import BannedEmail, Profile, profile_for


def make_user(username, password="Str0ngPass!xyz", email=None, **profile_fields):
    user = User.objects.create_user(username=username, password=password, email=email or f"{username}@example.com")
    profile = profile_for(user)
    for field, value in profile_fields.items():
        setattr(profile, field, value)
    if profile_fields:
        profile.save()
    return user


class SignupTests(TestCase):
    def signup(self, username="newuser", email="new@example.com"):
        return self.client.post(
            reverse("signup"),
            {"username": username, "email": email, "password1": "Str0ngPass!xyz", "password2": "Str0ngPass!xyz"},
        )

    def test_signup_is_free_with_full_access(self):
        response = self.signup()
        self.assertRedirects(response, reverse("home"), fetch_redirect_response=False)
        profile = profile_for(User.objects.get(username="newuser"))
        self.assertEqual(profile.subscription_type, Profile.SUBSCRIPTION_MONTHLY)
        self.assertEqual(profile.role, Profile.ROLE_USER)
        # No paywall: the app is reachable straight away.
        response = self.client.get(reverse("home"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(reverse("subscribe"), [url for url, _ in response.redirect_chain])

    def test_signup_requires_email(self):
        response = self.client.post(
            reverse("signup"),
            {"username": "noemail", "password1": "Str0ngPass!xyz", "password2": "Str0ngPass!xyz"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="noemail").exists())

    def test_banned_email_cannot_sign_up(self):
        BannedEmail.objects.create(email="Bad@Example.com")
        response = self.signup(username="badactor", email="bad@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="badactor").exists())

    def test_duplicate_email_rejected(self):
        make_user("existing", email="dupe@example.com")
        response = self.signup(username="second", email="dupe@example.com")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="second").exists())


class BanEnforcementTests(TestCase):
    def test_banned_user_is_signed_out(self):
        user = make_user("troublemaker")
        self.client.force_login(user)
        profile = profile_for(user)
        profile.is_banned = True
        profile.save()
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("login"))
        # Session was cleared.
        self.assertNotIn("_auth_user_id", self.client.session)


class ForcedPasswordChangeTests(TestCase):
    def test_flagged_user_is_redirected_to_password_form(self):
        user = make_user("resetme", must_change_password=True)
        self.client.force_login(user)
        response = self.client.get(reverse("home"))
        self.assertRedirects(response, reverse("password_change"))

    def test_changing_password_clears_flag(self):
        user = make_user("resetme", must_change_password=True)
        self.client.force_login(user)
        response = self.client.post(
            reverse("password_change"),
            {"old_password": "Str0ngPass!xyz", "new_password1": "N3wStr0ngPass!", "new_password2": "N3wStr0ngPass!"},
        )
        self.assertRedirects(response, reverse("user_settings"))
        self.assertFalse(profile_for(user).must_change_password)


class AdminPortalAccessTests(TestCase):
    def test_regular_user_gets_403(self):
        self.client.force_login(make_user("plain"))
        self.assertEqual(self.client.get(reverse("manage_users")).status_code, 403)

    def test_admin_role_gets_access(self):
        self.client.force_login(make_user("moderator", role=Profile.ROLE_ADMIN))
        self.assertEqual(self.client.get(reverse("manage_users")).status_code, 200)

    def test_superuser_gets_access_without_role(self):
        superuser = User.objects.create_superuser("root", "root@example.com", "Str0ngPass!xyz")
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(reverse("manage_users")).status_code, 200)

    def test_anonymous_redirected_to_login(self):
        response = self.client.get(reverse("manage_users"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)


class AdminPortalActionTests(TestCase):
    def setUp(self):
        self.admin = make_user("moderator", role=Profile.ROLE_ADMIN)
        self.target = make_user("member", email="member@example.com")
        self.client.force_login(self.admin)

    def test_update_subscription_and_billing(self):
        response = self.client.post(
            reverse("manage_user_update", args=[self.target.pk]),
            {"email": "member@example.com", "subscription_type": "lifetime", "role": "user"},
        )
        self.assertRedirects(response, reverse("manage_user_detail", args=[self.target.pk]))
        self.assertEqual(profile_for(self.target).subscription_type, Profile.SUBSCRIPTION_LIFETIME)

    def test_promote_to_admin(self):
        self.client.post(
            reverse("manage_user_update", args=[self.target.pk]),
            {"email": "member@example.com", "subscription_type": "monthly", "role": "admin"},
        )
        self.assertTrue(profile_for(self.target).is_admin)

    def test_admin_cannot_remove_own_role(self):
        self.client.post(
            reverse("manage_user_update", args=[self.admin.pk]),
            {"email": self.admin.email, "subscription_type": "monthly", "role": "user"},
        )
        self.assertTrue(profile_for(self.admin).is_admin)

    def test_ban_blocks_login_and_email(self):
        self.client.post(reverse("manage_user_ban", args=[self.target.pk]))
        self.target.refresh_from_db()
        profile = profile_for(self.target)
        self.assertTrue(profile.is_banned)
        self.assertFalse(self.target.is_active)
        self.assertTrue(BannedEmail.is_email_banned("member@example.com"))
        # A banned user cannot authenticate.
        self.assertFalse(self.client.login(username="member", password="Str0ngPass!xyz"))

    def test_unban_restores_access(self):
        self.client.post(reverse("manage_user_ban", args=[self.target.pk]))
        self.client.post(reverse("manage_user_unban", args=[self.target.pk]))
        self.target.refresh_from_db()
        self.assertFalse(profile_for(self.target).is_banned)
        self.assertTrue(self.target.is_active)
        self.assertFalse(BannedEmail.is_email_banned("member@example.com"))

    def test_admin_cannot_ban_self(self):
        self.client.post(reverse("manage_user_ban", args=[self.admin.pk]))
        self.assertFalse(profile_for(self.admin).is_banned)

    def test_force_password_change(self):
        self.client.post(reverse("manage_user_force_password", args=[self.target.pk]), {"enabled": "1"})
        self.assertTrue(profile_for(self.target).must_change_password)
        self.client.post(reverse("manage_user_force_password", args=[self.target.pk]), {"enabled": "0"})
        self.assertFalse(profile_for(self.target).must_change_password)

    def test_banned_email_management(self):
        self.client.post(reverse("manage_banned_email_add"), {"email": "Spam@Example.com", "reason": "spam"})
        entry = BannedEmail.objects.get(email="spam@example.com")
        self.client.post(reverse("manage_banned_email_remove", args=[entry.pk]))
        self.assertFalse(BannedEmail.objects.filter(email="spam@example.com").exists())

    def test_user_search(self):
        response = self.client.get(reverse("manage_users"), {"q": "member"})
        self.assertContains(response, "member@example.com")
