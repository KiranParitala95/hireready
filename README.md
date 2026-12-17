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
```

## Run
```
.\run.bat                    # starts the server at http://127.0.0.1:8000
pytest                       # runs the tests
```
API docs: http://127.0.0.1:8000/docs

## Endpoints
| Method and path | Auth | Purpose |
|---|---|---|
| GET /health | open | Liveness check for the deployment platform |
| GET /api/v1/auth/verify | X-API-Key | Confirms the caller's API key is accepted |

Protected endpoints need the header `X-API-Key: <one of the keys in API_KEYS>`.
Requests are limited to 20 per minute per client. Logs are JSON, one line per request,
each carrying the request id that is also returned in the `X-Request-ID` response header.

## Structure
Folders are added phase by phase, only when they are needed.
- app/main.py: FastAPI application, middleware and error handlers
- app/api/: routes and request dependencies (authentication, rate limiting)
- app/core/config.py: settings from environment
- app/core/logging.py: JSON logging with request ids
- app/core/rate_limit.py: fixed window rate limiter
- run.bat: starts the server
- tests/: automated tests
