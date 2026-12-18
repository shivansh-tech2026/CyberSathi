import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Provide a TestClient backed by a fresh temporary database."""
    monkeypatch.setattr(main, "DB", str(tmp_path / "test.db"))
    # Re-initialize the DB in the patched location before the client starts
    main._init_db()
    with TestClient(main.app) as c:
        yield c


# ---------------------------------------------------------------------------
# Core workflow
# ---------------------------------------------------------------------------

def test_questions(client):
    r = client.get("/api/questions")
    assert r.status_code == 200
    assert len(r.json()) == 10


def test_assessment_all_true(client):
    r = client.post("/api/assessment", json={"answers": [True] * 10})
    assert r.status_code == 200
    data = r.json()
    assert data["score"] == 100
    assert data["risk"] == "Low"
    assert data["recommendations"] == []


def test_assessment_all_false(client):
    r = client.post("/api/assessment", json={"answers": [False] * 10})
    assert r.status_code == 200
    data = r.json()
    assert data["score"] == 0
    assert data["risk"] == "Critical"
    assert len(data["recommendations"]) == 10


def test_assessment_validation_empty(client):
    assert client.post("/api/assessment", json={"answers": []}).status_code == 422


def test_assessment_validation_too_long(client):
    assert client.post("/api/assessment", json={"answers": [True] * 11}).status_code == 422


def test_history_accumulates(client):
    client.post("/api/assessment", json={"answers": [True] * 10})
    client.post("/api/assessment", json={"answers": [False] * 10})
    r = client.get("/api/history")
    assert r.status_code == 200
    assert len(r.json()) == 2


def test_history_clear(client):
    client.post("/api/assessment", json={"answers": [True] * 10})
    assert client.delete("/api/history").status_code == 200
    assert client.get("/api/history").json() == []


def test_report_pdf(client):
    r = client.post("/api/report", json={"answers": [True] * 10})
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF")


def test_static_root(client):
    assert client.get("/").status_code == 200


# ---------------------------------------------------------------------------
# Security headers (H-3: form-action must be present in CSP)
# ---------------------------------------------------------------------------

def test_security_headers(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    csp = r.headers["content-security-policy"]
    assert "form-action 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "base-uri 'none'" in csp
    assert r.headers["cache-control"] == "no-store"


# ---------------------------------------------------------------------------
# C-2: Corrupted history rows must be skipped, not crash the endpoint
# ---------------------------------------------------------------------------

def test_history_skips_corrupted_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB", str(tmp_path / "corrupt.db"))
    main._init_db()
    # Insert one valid and one corrupted row directly
    conn = sqlite3.connect(str(tmp_path / "corrupt.db"))
    conn.execute("INSERT INTO history(result) VALUES (?)", (json.dumps({"score": 50, "risk": "Medium", "categories": {}, "recommendations": []}),))
    conn.execute("INSERT INTO history(result) VALUES (?)", ("NOT_VALID_JSON{{{",))
    conn.commit()
    conn.close()

    with TestClient(main.app) as c:
        r = c.get("/api/history")
    assert r.status_code == 200
    records = r.json()
    # Only the valid row should be returned
    assert len(records) == 1
    assert records[0]["score"] == 50


# ---------------------------------------------------------------------------
# H-1: Total weight guard — cannot test at runtime since the assert fires at
# import time, but we verify QUESTIONS is non-empty and _TOTAL_WEIGHT is > 0
# ---------------------------------------------------------------------------

def test_total_weight_positive():
    assert main._TOTAL_WEIGHT > 0
    assert len(main.QUESTIONS) == 10


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
