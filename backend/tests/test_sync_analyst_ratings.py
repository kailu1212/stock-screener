# backend/tests/test_sync_analyst_ratings.py
from datetime import date
from unittest.mock import patch


SAMPLE_RECORDS = [
    {
        "rating_date": date(2026, 6, 11),
        "symbol": "2330",
        "analyst_source": "Factset",
        "action": "升",
        "old_rating": "買進",
        "new_rating": "強力買進",
        "old_target": 900.0,
        "new_target": 1100.0,
    },
    {
        "rating_date": date(2026, 6, 11),
        "symbol": "6274",
        "analyst_source": "Factset",
        "action": None,
        "old_rating": None,
        "new_rating": None,
        "old_target": None,
        "new_target": 1745.0,
    },
]


def test_sync_inserts_new_records(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating, SyncLog

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 2
    assert db_session.query(AnalystRating).count() == 2

    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log is not None
    assert log.status == "success"
    assert log.records == 2


def test_sync_upsert_no_duplicate(db_session):
    """同樣資料跑兩次 — 應 UPSERT 不重複插入。"""
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        sync_analyst_ratings(db_session)
        sync_analyst_ratings(db_session)
    assert db_session.query(AnalystRating).count() == 2


def test_sync_upsert_updates_changed_target(db_session):
    """同股同日同源、目標價改變 — 應 UPSERT 更新欄位。"""
    from backend.data.sync import sync_analyst_ratings
    from backend.models import AnalystRating

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=SAMPLE_RECORDS, create=True):
        sync_analyst_ratings(db_session)

    revised = [dict(SAMPLE_RECORDS[0], new_target=1200.0, action="升")]
    with patch("backend.data.sync.fetch_analyst_ratings", return_value=revised, create=True):
        sync_analyst_ratings(db_session)

    row = db_session.query(AnalystRating).filter_by(symbol="2330").one()
    assert row.new_target == 1200.0


def test_sync_empty_records_logged_as_skipped(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import SyncLog

    with patch("backend.data.sync.fetch_analyst_ratings", return_value=[], create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 0
    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log.status == "skipped"
    assert "empty" in (log.error_msg or "")


def test_sync_fetch_exception_logged_as_failed(db_session):
    from backend.data.sync import sync_analyst_ratings
    from backend.models import SyncLog

    def _boom():
        raise RuntimeError("simulated network failure")

    with patch("backend.data.sync.fetch_analyst_ratings", side_effect=_boom, create=True):
        n = sync_analyst_ratings(db_session)
    assert n == 0
    log = db_session.query(SyncLog).filter_by(sync_type="analyst_ratings").order_by(SyncLog.id.desc()).first()
    assert log.status == "failed"
    assert "simulated network failure" in (log.error_msg or "")
