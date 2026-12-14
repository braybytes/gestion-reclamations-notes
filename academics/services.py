"""Academic services.

``is_claim_window_open`` and ``get_open_claim_term`` are the only functions allowed
to decide whether a claim window is open; every other module must call them.
"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from .models import AcademicYear, Term

CLAIM_TIMEZONE = ZoneInfo("Africa/Douala")


class ClaimWindowStatus:
    UPCOMING = "upcoming"
    OPEN = "open"
    CLOSED = "closed"


def _local_today(now: dt.datetime | None = None) -> dt.date:
    now = now or timezone.now()
    if timezone.is_naive(now):
        now = now.replace(tzinfo=CLAIM_TIMEZONE)
    return now.astimezone(CLAIM_TIMEZONE).date()


def get_current_year() -> AcademicYear | None:
    return AcademicYear.objects.filter(is_current=True).first()


def get_term(year: AcademicYear | None, rank: int) -> Term | None:
    if year is None:
        return None
    return year.terms.filter(rank=rank).first()


def is_claim_window_open(term: Term, now: dt.datetime | None = None) -> bool:
    """Open from ``claim_start`` 00:00 to ``claim_end`` 23:59:59 (Africa/Douala)."""
    return term.claim_start <= _local_today(now) <= term.claim_end


def claim_window_status(term: Term, now: dt.datetime | None = None) -> str:
    if is_claim_window_open(term, now):
        return ClaimWindowStatus.OPEN
    if _local_today(now) < term.claim_start:
        return ClaimWindowStatus.UPCOMING
    return ClaimWindowStatus.CLOSED


def get_open_claim_term(now: dt.datetime | None = None) -> Term | None:
    """The term whose claim window is open (the latest one if several years overlap)."""
    today = _local_today(now)
    candidates = (
        Term.objects.select_related("academic_year")
        .filter(claim_start__lte=today, claim_end__gte=today)
        .order_by("-claim_start")
    )
    for term in candidates:
        if is_claim_window_open(term, now):
            return term
    return None


@transaction.atomic
def set_current_year(year: AcademicYear) -> AcademicYear:
    """Make ``year`` the only current year (the DB constraint backs this up)."""
    list(AcademicYear.objects.select_for_update().filter(is_current=True))
    AcademicYear.objects.filter(is_current=True).exclude(pk=year.pk).update(is_current=False)
    if not year.is_current:
        year.is_current = True
        year.save(update_fields=["is_current"])
    return year


@transaction.atomic
def save_year_with_terms(year: AcademicYear, first: Term, second: Term) -> AcademicYear:
    """Persist a year and its two terms together (both forms are already valid)."""
    year.save()
    for rank, term in ((1, first), (2, second)):
        term.academic_year = year
        term.rank = rank
        term.save()
    return year
