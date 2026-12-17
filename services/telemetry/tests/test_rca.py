import json

import pytest

import rca
from errors import AnalyzeError

EVIDENCE = {
    "incident_id": 1,
    "trigger_type": "service-b:error_rate",
    "incident_started_at": "2026-01-01T00:00:00Z",
    "window_start": "2026-01-01T00:00:00Z",
    "window_end": "2026-01-01T00:05:00Z",
    "total_items": 1,
    "returned_items": 1,
    "sampled": False,
    "items": [
        {"id": 7, "source": "metrics", "timestamp": "2026-01-01T00:01:00Z",
         "service": "service-b", "metric_name": "error_rate", "value": 1.0},
    ],
}


def reply(evidence_id):
    return json.dumps({"causes": [{"rank": 1, "summary": "s", "evidence_ids": [evidence_id],
                                   "justification": "j"}]})


def fake_model(monkeypatch, replies):
    queue = list(replies)
    monkeypatch.setattr(rca, "_call_gemini", lambda *a, **k: queue.pop(0))
    return queue


def test_accepts_grounded_report(monkeypatch):
    fake_model(monkeypatch, [reply(7)])
    assert rca.analyze_incident(EVIDENCE).causes[0].evidence_ids == [7]


def test_retries_once_when_model_cites_unknown_id(monkeypatch):
    queue = fake_model(monkeypatch, [reply(999), reply(7)])
    assert rca.analyze_incident(EVIDENCE).causes[0].evidence_ids == [7]
    assert queue == []


def test_rejects_report_that_stays_ungrounded(monkeypatch):
    fake_model(monkeypatch, [reply(999), reply(999)])
    with pytest.raises(AnalyzeError):
        rca.analyze_incident(EVIDENCE)
