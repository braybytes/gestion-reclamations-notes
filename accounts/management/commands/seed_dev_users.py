"""Create the development test accounts (refused outside DEBUG)."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from core.i18n import t

DEV_ADMIN = "admin@example.test"
DEV_STUDENT = "21L0042"


class Command(BaseCommand):
    help = "Create dev accounts: admin@example.test (admin) and 21L0042 (student)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError(t("cli.seed.debug_only"))
        password = settings.DEV_SEED_PASSWORD
        admin, created = User.objects.get_or_create(
            identifier=DEV_ADMIN,
            defaults={"role": User.Role.ADMIN, "is_staff": True, "is_superuser": True},
        )
        student, s_created = User.objects.get_or_create(
            identifier=DEV_STUDENT, defaults={"role": User.Role.STUDENT}
        )
        for user in (admin, student):
            user.set_password(password)
            user.save()
        self.stdout.write(t("cli.seed.done", admin=DEV_ADMIN, student=DEV_STUDENT))
