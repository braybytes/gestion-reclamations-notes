"""Create the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD, if absent.

Idempotent: safe to run at every container start. Does nothing when the variables
are missing or the account already exists (its password is never overwritten).
Useful on hosts without an interactive shell (e.g. Render free plan).
"""

import os

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from accounts.models import User
from core.i18n import t


class Command(BaseCommand):
    help = "Create the first administrator from ADMIN_EMAIL and ADMIN_PASSWORD (once)."

    def handle(self, *args, **options):
        email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not email or not password:
            self.stdout.write(t("cli.admin.skipped"))
            return
        try:
            validate_email(email)
        except ValidationError as exc:
            raise CommandError(t("people.errors.email_invalid")) from exc
        if User.objects.filter(identifier__iexact=email).exists():
            self.stdout.write(t("cli.admin.exists", email=email))
            return
        User.objects.create_superuser(email, password)
        self.stdout.write(t("cli.admin.created", email=email))
