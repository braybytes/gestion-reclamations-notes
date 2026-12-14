"""Custom user model, manager and student profile."""

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.db.models import Q

from core.i18n import t_lazy

MATRICULE_PATTERN = r"^[A-Z0-9]{3,20}$"
LEVEL_CHOICES = [(1, 1), (2, 2), (3, 3)]


class UserManager(BaseUserManager):
    """Manager for custom User model using `identifier` as username."""

    def get_by_natural_key(self, username):
        # Matricules are stored upper-case and emails lower-case: log in whatever the case.
        return self.get(identifier__iexact=username)

    def create_user(self, identifier, password=None, **extra_fields):
        """Create and save a regular user with the given identifier and password."""
        if not identifier:
            raise ValueError("The identifier field must be set.")
        identifier = str(identifier).strip()
        extra_fields.setdefault("is_active", True)
        user = self.model(identifier=identifier, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, identifier, password=None, **extra_fields):
        """Create and save a superuser with admin role."""
        extra_fields.setdefault("role", User.Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("must_change_password", False)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")

        return self.create_user(identifier, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Custom user model identified by matricule (student) or email (admin)."""

    class Role(models.TextChoices):
        STUDENT = "student", t_lazy("roles.student")
        ADMIN = "admin", t_lazy("roles.admin")

    class Language(models.TextChoices):
        FR = "fr", t_lazy("preferences.language.fr_name")
        EN = "en", t_lazy("preferences.language.en_name")

    identifier = models.CharField(max_length=150, unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    language = models.CharField(max_length=5, choices=Language.choices, default=Language.FR)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "identifier"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["identifier"]

    def __str__(self):
        return self.identifier

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN


class Student(models.Model):
    """Student profile; the matricule is the user's identifier."""

    user = models.OneToOneField(User, on_delete=models.PROTECT, related_name="student_profile")
    last_name = models.CharField(max_length=100)
    first_name = models.CharField(max_length=100)
    program = models.ForeignKey(
        "academics.Program", on_delete=models.PROTECT, related_name="students"
    )
    level = models.PositiveSmallIntegerField(choices=LEVEL_CHOICES)

    class Meta:
        ordering = ["user__identifier"]
        constraints = [
            models.CheckConstraint(
                condition=Q(level__gte=1, level__lte=3),
                name="accounts_student_level_range",
                violation_error_message=t_lazy("people.errors.level"),
            ),
        ]

    def __str__(self):
        return f"{self.matricule} · {self.full_name}"

    @property
    def matricule(self) -> str:
        return self.user.identifier

    @property
    def full_name(self) -> str:
        return f"{self.last_name.upper()} {self.first_name}"
