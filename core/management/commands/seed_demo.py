"""Demo data: current year with an open claim window, INF and GC programs with subjects
on the 6 semesters, one admin, 20 students, grades and claims in every state.

Refused outside DEBUG. ``--reset`` empties the database first.
"""

import datetime as dt
import random
from decimal import Decimal

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academics.models import AcademicYear, Program, Subject, Term, level_for_semester
from academics.services import _local_today
from accounts.models import Student, User
from claims import services as claim_services
from core.i18n import t
from grades.models import Grade

ADMIN_ID = "admin@example.test"

# Demo data (not interface text): programs and subject titles per cursus semester.
PROGRAMS = {
    "INF": (
        "Informatique",
        {
            1: [
                "Algorithmique",
                "Architecture des ordinateurs",
                "Mathématiques discrètes",
                "Anglais technique",
            ],
            2: ["Programmation C", "Systèmes d'exploitation", "Analyse", "Expression écrite"],
            3: ["Bases de données", "Programmation objet", "Probabilités", "Réseaux 1"],
            4: ["Génie logiciel", "Développement web", "Statistiques", "Réseaux 2"],
            5: [
                "Théorie des langages",
                "Systèmes distribués",
                "Recherche opérationnelle",
                "Compilation",
            ],
            6: ["Sécurité informatique", "Intelligence artificielle", "Gestion de projet", "Stage"],
        },
    ),
    "GC": (
        "Génie civil",
        {
            1: ["Mathématiques 1", "Dessin technique", "Physique générale", "Anglais technique"],
            2: ["Mathématiques 2", "Topographie", "Mécanique générale", "Expression écrite"],
            3: ["Résistance des matériaux", "Matériaux de construction", "Hydraulique", "Géologie"],
            4: ["Béton armé 1", "Mécanique des sols", "Routes", "Métré"],
            5: ["Béton armé 2", "Fondations", "Charpente métallique", "Ouvrages d'art"],
            6: ["Gestion de chantier", "Hydrologie urbaine", "Projet de fin d'études", "Stage"],
        },
    ),
}

LAST_NAMES = [
    "Abena",
    "Bilong",
    "Essomba",
    "Fotso",
    "Kamga",
    "Mballa",
    "Ngono",
    "Nkoulou",
    "Owona",
    "Tchoupo",
    "Atangana",
    "Djoumessi",
    "Ekotto",
    "Fouda",
    "Kenfack",
    "Manga",
    "Ndzana",
    "Onana",
    "Tagne",
    "Zambo",
]
FIRST_NAMES = [
    "Aline",
    "Boris",
    "Carine",
    "Didier",
    "Estelle",
    "Franck",
    "Grâce",
    "Hervé",
    "Inès",
    "Joël",
    "Larissa",
    "Marc",
    "Nadège",
    "Olivier",
    "Patricia",
    "Rodrigue",
    "Sandrine",
    "Thierry",
    "Vanessa",
    "Yannick",
]
REASONS = [
    "La note affichée ne correspond pas à celle de ma copie corrigée remise en salle.",
    "Je pense qu'une partie de l'exercice 3 n'a pas été prise en compte dans le total.",
    "Ma note de contrôle continu semble absente du calcul de la moyenne de cette matière.",
    "Il y a probablement une erreur de report entre la feuille d'émargement et le relevé.",
]


def _year_dates(today):
    start_year = today.year if today.month >= 9 else today.year - 1
    year_start, year_end = dt.date(start_year, 9, 1), dt.date(start_year + 1, 8, 31)
    s1 = (year_start, dt.date(start_year + 1, 2, 15))
    s2 = (dt.date(start_year + 1, 2, 16), year_end)
    open_rank = 1 if s1[0] <= today <= s1[1] else 2
    if open_rank == 1:
        claims = {
            1: (max(s1[0], today - dt.timedelta(days=3)), today + dt.timedelta(days=10)),
            2: (dt.date(start_year + 1, 7, 1), dt.date(start_year + 1, 7, 25)),
        }
    else:
        claims = {
            1: (dt.date(start_year + 1, 1, 20), dt.date(start_year + 1, 2, 10)),
            2: (
                max(s2[0], today - dt.timedelta(days=3)),
                min(year_end, today + dt.timedelta(days=10)),
            ),
        }
    label = f"{start_year}-{start_year + 1}"
    return label, (year_start, year_end), {1: s1, 2: s2}, claims, open_rank


class Command(BaseCommand):
    help = "Load demo data (DEBUG only). --reset empties the database first."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true")

    def handle(self, *args, reset=False, **options):
        if not settings.DEBUG:
            raise CommandError(t("cli.seed.debug_only"))
        if reset:
            call_command("flush", interactive=False, verbosity=0)
        elif AcademicYear.objects.exists() or Student.objects.exists():
            raise CommandError(t("cli.demo.not_empty"))
        password = settings.DEV_SEED_PASSWORD
        with transaction.atomic():
            summary = self._seed(password)
        self._print(summary, password)

    # ------------------------------------------------------------------

    def _seed(self, password):
        rng = random.Random(2026)
        today = _local_today()
        label, (year_start, year_end), terms, claims, open_rank = _year_dates(today)
        year = AcademicYear.objects.create(
            label=label, start_date=year_start, end_date=year_end, is_current=True
        )
        for rank in (1, 2):
            term = Term(
                academic_year=year,
                rank=rank,
                start_date=terms[rank][0],
                end_date=terms[rank][1],
                claim_start=claims[rank][0],
                claim_end=claims[rank][1],
            )
            term.full_clean()
            term.save()

        admin = User.objects.create_user(
            ADMIN_ID, password, role=User.Role.ADMIN, is_staff=True, is_superuser=True
        )

        subjects = {}
        for code, (name, by_semester) in PROGRAMS.items():
            program = Program.objects.create(code=code, name=name)
            for semester, titles in by_semester.items():
                for number, title in enumerate(titles, start=1):
                    subjects[(code, semester, number)] = Subject.objects.create(
                        program=program,
                        cursus_semester=semester,
                        number=number,
                        level=level_for_semester(semester),
                        title=title,
                    )

        students = []
        programs = {p.code: p for p in Program.objects.all()}
        for i in range(20):
            code = "INF" if i < 10 else "GC"
            level = (i % 3) + 1
            user = User.objects.create_user(
                f"{25 - level}L{1001 + i}", password, role=User.Role.STUDENT
            )
            students.append(
                Student.objects.create(
                    user=user,
                    last_name=LAST_NAMES[i],
                    first_name=FIRST_NAMES[i],
                    program=programs[code],
                    level=level,
                )
            )

        grades = []
        for student in students:
            for semester in (2 * student.level - 1, 2 * student.level):
                for number in range(1, 5):
                    value = Decimal(rng.randrange(16, 75)) / 4  # 4.00 .. 18.50, quarter points
                    grades.append(
                        Grade(
                            student=student,
                            subject=subjects[(student.program.code, semester, number)],
                            academic_year=year,
                            value=value,
                        )
                    )
        Grade.objects.bulk_create(grades)

        # Claims in every state, on grades of the semester whose window is open.
        eligible = [
            g
            for g in Grade.objects.select_related("student__user", "subject").order_by("pk")
            if g.subject.term_rank == open_rank
        ]
        plan = ["submitted"] * 3 + ["in_review"] * 2 + ["accepted"] * 2 + ["rejected"] * 2
        used_students, states = set(), {}
        for grade in eligible:
            if not plan:
                break
            if grade.student_id in used_students:
                continue
            used_students.add(grade.student_id)
            state = plan.pop(0)
            claim = claim_services.submit_claim(
                user=grade.student.user, grade_id=grade.pk, reason=rng.choice(REASONS)
            )
            if state != "submitted":
                claim_services.take_in_review(actor=admin, claim_id=claim.pk)
            if state == "accepted":
                new_value = min(Decimal("20"), grade.value + Decimal("2.5"))
                claim_services.decide(
                    actor=admin,
                    claim_id=claim.pk,
                    accept=True,
                    response="Erreur de report confirmée après vérification de la copie.",
                    new_value=new_value,
                )
            elif state == "rejected":
                claim_services.decide(
                    actor=admin,
                    claim_id=claim.pk,
                    accept=False,
                    response="Copie revérifiée : la note attribuée est correcte.",
                )
            states[state] = states.get(state, 0) + 1

        return {
            "year": label,
            "open_rank": open_rank,
            "claim_end": claims[open_rank][1],
            "students": students,
            "grades": len(grades),
            "claims": states,
        }

    def _print(self, summary, password):
        out = self.stdout
        out.write(t("cli.demo.done", year=summary["year"], grades=summary["grades"]))
        out.write(
            t("cli.demo.window", rank=summary["open_rank"], date=summary["claim_end"].isoformat())
        )
        out.write(
            t(
                "cli.demo.claims",
                **{
                    k: summary["claims"].get(k, 0)
                    for k in ("submitted", "in_review", "accepted", "rejected")
                },
            )
        )
        out.write("")
        out.write(t("cli.demo.credentials", password=password))
        out.write(f"  {ADMIN_ID:<22} admin")
        for student in summary["students"]:
            track = f"{student.program.code} L{student.level}"
            out.write(f"  {student.matricule:<22} {track}  {student.full_name}")
