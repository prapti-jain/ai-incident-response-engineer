from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

import anomaly_detector as ad
from database import Base
from models import Incident, Metric


@compiles(JSONB, "sqlite")
def _jsonb_on_sqlite(element, compiler, **kw):
    return "JSON"


@pytest.fixture
def db():
    ad._trackers.clear()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def add_metrics(db, values, seconds_ago):
    when = datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)
    for value in values:
        db.add(Metric(service="service-a", metric_name="latency_ms", value=value, timestamp=when))
    db.commit()


def incidents(db):
    return db.scalars(select(Incident)).all()


@pytest.mark.parametrize(
    "baseline, recent, expected",
    [
        ([100, 102, 98, 101], [101], False),
        ([100, 102, 98, 101], [500], True),
        ([0, 0, 0], [0], False),
        ([0, 0, 0], [1], True),
    ],
)
def test_three_sigma_rule(baseline, recent, expected):
    assert ad.evaluate_metric(baseline, recent)[0] is expected


def test_skips_when_data_is_insufficient():
    assert "insufficient baseline" in ad.evaluate_metric([100], [500])[4]
    assert "no recent samples" in ad.evaluate_metric([100, 100, 100], [])[4]


def test_spike_opens_exactly_one_incident(db):
    add_metrics(db, [100, 101, 99], seconds_ago=120)
    add_metrics(db, [900], seconds_ago=5)
    ad.run_detection_cycle(db)
    ad.run_detection_cycle(db)
    assert [i.status for i in incidents(db)] == ["open"]


def test_incident_resolves_after_recovery_window(db, monkeypatch):
    monkeypatch.setattr(ad, "RECOVERY_SECONDS", 0)
    add_metrics(db, [100, 101, 99], seconds_ago=120)
    add_metrics(db, [900], seconds_ago=5)
    ad.run_detection_cycle(db)

    db.query(Metric).filter(Metric.value == 900).delete()
    add_metrics(db, [100], seconds_ago=5)
    ad.run_detection_cycle(db)  # starts the recovery timer
    ad.run_detection_cycle(db)  # resolves

    assert [i.status for i in incidents(db)] == ["resolved"]
