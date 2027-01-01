"""Grant the sethcstenzel account a lifetime subscription (full product access)
and the admin role."""

from django.db import migrations


def set_lifetime_admin(apps, schema_editor):
    User = apps.get_model("auth", "User")
    Profile = apps.get_model("accounts", "Profile")
    user = User.objects.filter(username="sethcstenzel").first()
    if user is None:
        return
    profile, _ = Profile.objects.get_or_create(user=user)
    profile.subscription_type = "lifetime"
    profile.role = "admin"
    profile.save(update_fields=["subscription_type", "role"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_bannedemail_remove_profile_is_subscribed_and_more"),
    ]

    operations = [
        migrations.RunPython(set_lifetime_admin, migrations.RunPython.noop),
    ]
