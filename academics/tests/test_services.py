import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from academics import services
from academics.services import ClaimWindowStatus

from .factories import make_year

pytestmark = pytest.mark.django_db
DOUALA = ZoneInfo("Africa/Douala")


def at(year, month, day, hour=12, minute=0, second=0, tz=DOUALA):
    return dt.datetime(year, month, day, hour, minute, second, tzinfo=tz)


@pytest.fixture
def first_term():
    # S1 claim window: 2027-02-01 .. 2027-02-20 (inclusive)
    return services.get_term(make_year(current=True), 1)


def test_claim_window_bounds(first_term):
    assert not services.is_claim_window_open(first_term, at(2027, 1, 31, 23, 59, 59))  # day before
    assert services.is_claim_window_open(first_term, at(2027, 2, 1, 0, 0, 0))  # first day
    assert services.is_claim_window_open(first_term, at(2027, 2, 20, 23, 59, 59))  # last day
    assert not services.is_claim_window_open(first_term, at(2027, 2, 21, 0, 0, 0))  # day after


def test_claim_window_uses_douala_time(first_term):
    # 2027-02-20 23:30 UTC is already 2027-02-21 00:30 in Douala (UTC+1): closed.
    assert not services.is_claim_window_open(first_term, at(2027, 2, 20, 23, 30, tz=dt.UTC))
    # 2027-01-31 23:30 UTC is 2027-02-01 00:30 in Douala: open.
    assert services.is_claim_window_open(first_term, at(2027, 1, 31, 23, 30, tz=dt.UTC))


def test_claim_window_status(first_term):
    assert services.claim_window_status(first_term, at(2027, 1, 15)) == ClaimWindowStatus.UPCOMING
    assert services.claim_window_status(first_term, at(2027, 2, 10)) == ClaimWindowStatus.OPEN
    assert services.claim_window_status(first_term, at(2027, 3, 1)) == ClaimWindowStatus.CLOSED


def test_get_open_claim_term(first_term):
    assert services.get_open_claim_term(at(2027, 2, 10)) == first_term
    assert services.get_open_claim_term(at(2027, 7, 25, 23)).rank == 2
    assert services.get_open_claim_term(at(2027, 4, 1)) is None


def test_current_year_and_terms():
    assert services.get_current_year() is None
    year = make_year(current=True)
    assert services.get_current_year() == year
    assert services.get_term(year, 2).rank == 2
    assert services.get_term(None, 1) is None


def test_set_current_year_keeps_a_single_current_year():
    old = make_year("2025-2026", 2025, current=True)
    new = make_year("2026-2027", 2026)
    services.set_current_year(new)
    old.refresh_from_db()
    new.refresh_from_db()
    assert (old.is_current, new.is_current) == (False, True)
    assert services.get_current_year() == new
