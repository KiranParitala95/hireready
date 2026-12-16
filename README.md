# HireReady

Multi-agent system (Profile Analyzer, ATS Optimization, Resume Writer, Reviewer) behind a secured FastAPI service.

Submitted as: Enterprise AI Resume Generator Agent (GenAI capstone, LLM Axis programme).

## Setup
```
python -m venv venv
venv\Scripts\activate        # Windows
source venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
cp .env.example .env         # then add your keys
uvicorn app.main:app --reload
pytest
```

## Structure
Folders are added phase by phase, only when they are needed.
- app/main.py: FastAPI application
- app/core/config.py: settings from environment
- tests/: automated tests
