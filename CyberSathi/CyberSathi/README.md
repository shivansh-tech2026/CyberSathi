# CyberSathi — Digital Safety Checkup System
Your personal companion for a safer digital life.

A local educational assessment tool for everyday internet users. It estimates risk from self-reported habits, not verified device findings. No external scanning or paid APIs.

## Windows quickstart
Open PowerShell in the extracted CyberSathi folder.
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000. On Linux/macOS use `.venv/bin/python` instead. Docker alternative: `docker compose up --build`.

## Architecture
```mermaid
flowchart LR
  Browser --> FastAPI --> Scoring
  Scoring --> SQLite
  Scoring --> PDF
  Browser --> OfflineTools[Local JS safety tools]
```
## Tests
`python -m pytest -q`

## Demo
See docs/DEMO.md. Sample profiles are built into the checkup page. Use fictional inputs only.

## Limitations
Rule-based estimates can miss threats and produce false positives. Hindi transliteration is limited to assessment questions. No authentication: run locally for a single user only. History stores scores and recommendations, not passwords or message contents. No external URL reputation checks. Browser UI and Docker require manual verification on your machine.

## Roadmap
Full bilingual interface, richer quiz, progress charts, accessibility testing, dependency scanning and authenticated multi-user deployment.
