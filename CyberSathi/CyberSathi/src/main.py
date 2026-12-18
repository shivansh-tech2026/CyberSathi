from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
import io
import json
import logging
import os
import sqlite3
from typing import NamedTuple

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from reportlab.pdfgen import canvas

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DB = os.getenv("CYBERSATHI_DB", str(ROOT / "local.db"))

# ---------------------------------------------------------------------------
# Domain model — named fields instead of positional magic-index tuples (L-1)
# ---------------------------------------------------------------------------

class Question(NamedTuple):
    category: str
    en: str
    hi: str
    recommendation: str
    weight: int


QUESTIONS: list[Question] = [
    Question("Accounts",  "Do you use unique passwords?",                            "Kya aap alag passwords use karte hain?",                      "Use unique passwords for each account.",                   3),
    Question("Accounts",  "Is two-factor authentication enabled?",                   "Kya 2FA chalu hai?",                                          "Enable two-factor authentication.",                        3),
    Question("Device",    "Do you install security updates?",                        "Kya aap updates install karte hain?",                         "Install security updates regularly.",                      3),
    Question("Device",    "Do you lock your device?",                                "Kya device lock hai?",                                        "Enable a screen lock.",                                    2),
    Question("Browsing",  "Do you verify unexpected links?",                         "Kya links verify karte hain?",                                "Verify links through official sources.",                   3),
    Question("Browsing",  "Do you avoid sensitive transactions on public Wi-Fi?",    "Kya public Wi-Fi par sensitive transactions se bachte hain?", "Use a trusted network for sensitive transactions.",        2),
    Question("Privacy",   "Do you review app permissions?",                          "Kya app permissions check karte hain?",                       "Remove unnecessary app permissions.",                      2),
    Question("Privacy",   "Do you limit public personal information?",               "Kya personal information private rakhte hain?",               "Review social media privacy settings.",                    2),
    Question("Recovery",  "Do you keep backups?",                                    "Kya backup rakhte hain?",                                     "Keep regular backups.",                                    2),
    Question("Fraud",     "Do you keep OTPs private?",                               "Kya OTP private rakhte hain?",                                "Never share OTPs.",                                        3),
]

# Guard against an accidentally empty question list (H-1)
_TOTAL_WEIGHT = sum(q.weight for q in QUESTIONS)
assert _TOTAL_WEIGHT > 0, "QUESTIONS list must contain at least one question"


# ---------------------------------------------------------------------------
# Database helpers — proper lifecycle management (C-1)
# ---------------------------------------------------------------------------

def _init_db() -> None:
    """Create the history table once at startup."""
    with _db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS history "
            "(id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP, result TEXT NOT NULL)"
        )


@contextmanager
def _db():
    """Open a SQLite connection and always close it on exit (C-1)."""
    conn = sqlite3.connect(DB)
    try:
        yield conn
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Application factory with lifespan (C-1 / startup initialization)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    _init_db()
    yield


app = FastAPI(title="CyberSathi", lifespan=lifespan)


# ---------------------------------------------------------------------------
# Security headers middleware (H-3: added form-action directive)
# ---------------------------------------------------------------------------

@app.middleware("http")
async def _security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"
    )
    response.headers["Cache-Control"] = "no-store"
    return response


# ---------------------------------------------------------------------------
# Scoring logic
# ---------------------------------------------------------------------------

class Assessment(BaseModel):
    answers: list[bool] = Field(min_length=len(QUESTIONS), max_length=len(QUESTIONS))


def _evaluate(answers: list[bool]) -> dict:
    score = round(100 * sum(q.weight for q, a in zip(QUESTIONS, answers) if a) / _TOTAL_WEIGHT)
    categories: dict[str, int] = {}
    for category in dict.fromkeys(q.category for q in QUESTIONS):
        pairs = [(q, a) for q, a in zip(QUESTIONS, answers) if q.category == category]
        cat_total = sum(q.weight for q, _ in pairs)
        categories[category] = round(100 * sum(q.weight for q, a in pairs if a) / cat_total)
    risk = "Low" if score >= 80 else "Medium" if score >= 60 else "High" if score >= 35 else "Critical"
    recommendations = [q.recommendation for q, a in zip(QUESTIONS, answers) if not a]
    return dict(score=score, risk=risk, categories=categories, recommendations=recommendations)


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.get("/api/questions")
def get_questions():
    return [dict(category=q.category, en=q.en, hi=q.hi) for q in QUESTIONS]


@app.post("/api/assessment")
def post_assessment(body: Assessment):
    result = _evaluate(body.answers)
    try:
        with _db() as conn:
            conn.execute(
                "INSERT INTO history(result) VALUES (?)", (json.dumps(result),)
            )
            conn.commit()
    except sqlite3.Error as exc:
        # H-2: propagate DB write failure instead of silently returning success
        logger.error("Failed to save assessment: %s", exc)
        raise HTTPException(status_code=503, detail="Could not save assessment. Please try again.")
    return result


@app.get("/api/history")
def get_history():
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, created, result FROM history ORDER BY id DESC LIMIT 100"
        ).fetchall()
    records = []
    for row_id, created, raw in rows:
        try:                                # C-2: skip corrupted rows gracefully
            data = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Skipping corrupted history row id=%s", row_id)
            continue
        records.append(dict(id=row_id, created=created, **data))
    return records


@app.delete("/api/history")
def delete_history():
    with _db() as conn:
        conn.execute("DELETE FROM history")
        conn.commit()
    return {"cleared": True}


@app.post("/api/report")
def post_report(body: Assessment):
    r = _evaluate(body.answers)
    buf = io.BytesIO()
    p = canvas.Canvas(buf)
    p.setTitle("CyberSathi Safety Report")

    # C-3: page-overflow guard — start a new page when Y gets too low
    PAGE_BOTTOM = 80

    def _new_page():
        nonlocal y
        p.showPage()
        p.setFont("Helvetica", 13)
        y = 780

    p.setFont("Helvetica-Bold", 22)
    p.drawString(45, 790, "CyberSathi | Digital Safety Report")
    p.setFont("Helvetica", 13)
    p.drawString(45, 755, f"Score: {r['score']}/100 | Estimated risk: {r['risk']}")
    y = 720
    for k, v in r["categories"].items():
        if y < PAGE_BOTTOM:
            _new_page()
        p.drawString(45, y, f"{k}: {v}%")
        y -= 23

    y -= 15
    if y < PAGE_BOTTOM:
        _new_page()
    p.drawString(45, y, "Recommended actions:")
    y -= 25

    for s in r["recommendations"] or ["Maintain your current safety practices."]:
        if y < PAGE_BOTTOM:
            _new_page()
        p.drawString(45, y, s)
        y -= 23

    p.setFont("Helvetica", 10)
    p.drawString(45, 45, "Self-reported assessment only; not a security certification.")
    p.save()
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=CyberSathi-report.pdf"},
    )


@app.get("/health")
def health():
    return {"status": "ok"}


app.mount("/", StaticFiles(directory=ROOT / "web", html=True), name="web")
