"""Account management rules (students and administrators).

Views only collect input; every rule lives here.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction

from core.i18n import t

from .models import Student, User
from .passwords import assign_temporary_password


class AccountError(ValidationError):
    pass


@transaction.atomic
def create_student(*, matricule, last_name, first_name, program, level) -> tuple[Student, str]:
    user = User(identifier=matricule.strip().upper(), role=User.Role.STUDENT)
    password = assign_temporary_password(user)
    user.save()
    student = Student.objects.create(
        user=user,
        last_name=last_name.strip(),
        first_name=first_name.strip(),
        program=program,
        level=level,
    )
    return student, password


@transaction.atomic
def create_admin(*, email) -> tuple[User, str]:
    """The email is only an identifier: nothing is ever sent to it."""
    user = User(identifier=email.strip().lower(), role=User.Role.ADMIN)
    password = assign_temporary_password(user)
    user.save()
    return user, password


def reset_password(*, actor: User, target: User) -> str:
    if actor.pk == target.pk:
        raise AccountError(t("people.errors.reset_self"), code="reset_self")
    password = assign_temporary_password(target)
    target.save(update_fields=["password", "must_change_password", "updated_at"])
    return password


@transaction.atomic
def set_active(*, actor: User, target: User, active: bool) -> User:
    """Activate/deactivate an account; at least one active admin must always remain."""
    if not active:
        if actor.pk == target.pk:
            raise AccountError(t("people.errors.deactivate_self"), code="deactivate_self")
        if target.role == User.Role.ADMIN:
            active_admins = list(
                User.objects.select_for_update()
                .filter(role=User.Role.ADMIN, is_active=True)
                .values_list("pk", flat=True)
            )
            if [pk for pk in active_admins if pk != target.pk] == []:
                raise AccountError(t("people.errors.last_admin"), code="last_admin")
    target = User.objects.select_for_update().get(pk=target.pk)
    target.is_active = active
    target.save(update_fields=["is_active", "updated_at"])
    return target
