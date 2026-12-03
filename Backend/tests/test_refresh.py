from datetime import date, datetime, timezone

from app.data.models import Announcement, CompanySnapshot, Quote
from app.jobs.refresh import alerts_for, next_run


def test_next_run_skips_weekend():
    friday_evening = datetime(2026, 12, 4, 14, 0, tzinfo=timezone.utc)  # 19:00 PKT, after the run time
    assert next_run(friday_evening).date() == date(2026, 12, 7)        # Monday
    thursday_morning = datetime(2026, 12, 3, 4, 0, tzinfo=timezone.utc)  # 09:00 PKT
    assert next_run(thursday_morning).hour == 16                         # same day, 16:30


def test_alerts_for_big_move_and_results():
    today = date(2026, 12, 3)
    snap = CompanySnapshot(
        symbol="FFC", quote=Quote(price=600, change_pct=-6.1),
        announcements=[
            Announcement(date=today, title="Financial Results for the Quarter", category="results"),
            Announcement(date=today, title="Appointment of Director", category="other"),
            Announcement(date=date(2026, 12, 1), title="Interim Dividend", category="dividend"),
        ],
    )
    kinds = [k for k, _, _ in alerts_for(snap, today)]
    assert kinds == ["move", "results"]  # old dividend and "other" news are skipped
