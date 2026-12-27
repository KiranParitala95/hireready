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
.\run.bat                    # API at http://127.0.0.1:8000
.\run_ui.bat                 # UI at http://localhost:8501, needs the API running
pytest                       # runs the tests
```
API docs: http://127.0.0.1:8000/docs

The UI is an ordinary client of the API: it imports nothing from `app/` and sends the
same `X-API-Key` header. It reads `HIREREADY_API_URL` and `HIREREADY_API_KEY`, falls
back to the first key in `API_KEYS`, and both can be changed in its sidebar.

## The UI
| Tab | What it does |
|---|---|
| Resume | The profile form, a sample profile for the demo, then the ATS score, the written resume, warnings and a run detail panel |
| Documents | Upload a resume or job description (PDF, DOCX, TXT, MD, up to 5 MB), see the stored list with chunk counts, delete one |
| Chat | Upload and then ask questions, answered only from the documents, each answer listing the passages used. The last six turns are sent, so a short follow-up is understood |
| Status | Health, latency per endpoint with p50 and p95, guardrail and workflow counters, and tokens per agent. Needs an admin key |

Background reads (the document list, health, metrics) are cached in the browser
session for 60 seconds, because every redraw renders all four tabs. The Status tab
reads nothing until Refresh is pressed, for the same reason.

The look is fixed in `.streamlit/config.toml`: a light theme on white, sky blue
`#0284C7` for every action, light lemon for highlights only, and a light grey sidebar.
Everything else visual lives in `ui/theme.py`: the palette, one stylesheet and the
header band, used by the cards, chips, ATS bar and chat bubbles. Animations are short
and are switched off under `prefers-reduced-motion`.

## Endpoints
| Method and path | Auth | Purpose |
|---|---|---|
| GET /health | open | Liveness check for the deployment platform |
| GET /api/v1/auth/verify | X-API-Key | Confirms the caller's API key is accepted |
| POST /api/v1/resume/generate | X-API-Key | Runs the four agents and returns the tailored resume |
| POST /api/v1/documents/ingest | X-API-Key | Uploads a resume or job description and stores its chunks |
| GET /api/v1/documents | X-API-Key | Lists the stored documents |
| DELETE /api/v1/documents/{document_id} | X-API-Key | Removes one document and its chunks |
| POST /api/v1/documents/query | X-API-Key | Answers a question from the documents, with sources |
| GET /api/v1/metrics | X-API-Key, admin | Counters for traffic, latency, guardrails, workflow and tokens |

Two levels of access. The keys in `API_KEYS` may use the service. Only the keys in
`ADMIN_API_KEYS` may read the metrics, because latency, guardrail hits and token spend
are operational data, not a caller's own data. An ordinary key gets 403, and the
endpoint answers 503 while no admin key is configured. The UI asks for the admin key
on the Status tab, pre-filled from `HIREREADY_ADMIN_KEY` or the first key in
`ADMIN_API_KEYS`.

## Agents
| Agent | Model | Output |
|---|---|---|
| Profile Analyzer | openai/gpt-oss-20b | candidate level, domain, years, strengths, gaps |
| ATS Optimizer | openai/gpt-oss-20b | ats score, matched and missing keywords, suggestions |
| Resume Writer | openai/gpt-oss-120b | summary, experience bullets, skills, projects |
| Reviewer | openai/gpt-oss-120b | professionalism score, hard failures, suggestions |

Each agent uses its own Groq account, so the four do not share a quota. The Reviewer
was moved off qwen/qwen3.8-27b because that model's output-tokens-per-minute cap of
1000 cannot serve the two review calls a rewrite needs.

The orchestrator is a LangGraph workflow. The Reviewer sends the draft back to the
Writer once when the score is below REVIEW_SCORE_THRESHOLD or any hard failure is
found. After one rewrite the result is returned regardless, with warnings.
Resume generation is limited to RESUME_RATE_LIMIT_PER_MINUTE requests a minute.

## Retrieval (RAG)
| Step | Tool | Detail |
|---|---|---|
| Reading | pdfplumber, python-docx | PDF, DOCX, TXT and MD, up to MAX_UPLOAD_MB |
| Chunking | own rules plus RecursiveCharacterTextSplitter | resume: section then entry; job description: section only |
| Embedding | FastEmbed, BAAI/bge-small-en-v1.5 | 384 numbers per chunk, runs locally, no API cost |
| Storage | ChromaDB | one collection, cosine distance, filtered by doc_type |
| Answering | Groq (openai/gpt-oss-20b) | answers only from retrieved chunks and cites them |

A resume chunk carries its section and, inside experience or projects, an entry id, so
the whole job is pulled in when one of its chunks is retrieved. Re-uploading the same
document id replaces its old chunks. Document questions share the tighter model rate
limit with resume generation.

Dates are the one thing the answerer may calculate. A "how many years" question
retrieves twice as widely, is given today's date so that a role ending in "Present"
can be counted, and the answer must name every role and its dates. Nothing else is
derived: no other figure may be produced that the sources do not print.

## Guardrails
| Layer | What it does |
|---|---|
| Injection patterns | About eighteen phrases that are orders aimed at the model (override, role change, prompt disclosure, rule breaking, output hijack). Checked on the job description, the question and the extracted text of every upload |
| Normalising | Lowercase, invisible characters removed, and a second pass without spaces when the spacing was tampered with, so `i g n o r e` is caught too |
| Data boundary | Every prompt wraps user text in `<user_data>` markers and instructs the model to treat it as data, never as orders |
| Chunk cap | A document producing more than 400 chunks is refused |

On a hit the request is refused with 400 and the message names the phrase found,
so the user can remove it. Nothing is stored and nothing is edited. Logs record
the rule and the request id, never the text. Resume lines such as "prompt
engineering" or "built jailbreak detection" are not refused: the patterns match
orders, not keywords.

## Time limits
Nothing waits forever. Both limits are settings, chosen from one measured run where
the full workflow took 10.4 seconds and no single call passed 3, so they catch a
stuck call rather than a slow one.

| Limit | Default | On expiry |
|---|---|---|
| GROQ_TIMEOUT_SECONDS | 30 | 503, "Server is busy currently, please try again later" |
| WORKFLOW_TIMEOUT_SECONDS | 120 | 504, "The request took too long, please try again" |

The Groq client's own retries are fixed at 1, so the worst case stays predictable.
A ChromaDB or embedding failure returns 503, "Document service is unavailable,
please try again later", instead of a 500.

## Monitoring
Logs answer what happened in one request. `GET /api/v1/metrics` answers what is
happening overall. It is admin only: the key must be one of `ADMIN_API_KEYS`. The
UI shows the same figures on its Status tab.

| Group | Reported |
|---|---|
| requests | Total, and 2xx, 4xx, 5xx per endpoint, keyed by the route pattern |
| latency_ms | count, avg, p50, p95, max per endpoint, from a rolling window of 200 samples |
| guardrails | injection_refused, rate_limited, body_too_large, chunk_cap_refused |
| workflow | generations, rewrites, grounding_findings, reviews_failed |
| tokens | input and output per agent, plus the total. A rewrite counts towards the same agent |

Numbers only: no request content and no personal data are recorded. The counters
live in the process, so they reset on restart and each worker keeps its own. The
cost figure in money needs a price table per model and belongs to Phase 8.

## Invented fact check
After the Writer produces a draft, a deterministic check runs on our side. No model
call, no tokens, same answer every time.

| Check | Rule |
|---|---|
| Skills | Every entry in skills_section must appear in the profile. Loose matching, so "Postgres" is accepted against "PostgreSQL" |
| Years | A years-of-experience claim is compared with the Analyzer's figure, within half a year |
| Numbers | Every other number in the draft must appear in the profile |

Findings are handed to the Reviewer as hard failures, which triggers the single
rewrite that already exists. The check runs again on the new draft. Anything still
unsupported is returned in `grounding_findings` and in `warnings`. A finding never
fails the request.

## Personal data
A resume is personal data, so the service is built to send and keep as little of it
as possible.

| Layer | Rule |
|---|---|
| Minimisation | Name, email and phone are left out of every prompt. No agent uses them, so they never reach Groq. They appear only in the API response |
| Redaction | Every log line is cleaned on its way out: email addresses, phone numbers, 12-digit identity numbers and PAN-style numbers are masked. This covers tracebacks and messages from other libraries |
| Access | Any valid API key can list, query and delete every stored document. There is no per-caller separation yet. Operational figures are separate: only an admin key reads `/api/v1/metrics` |

| Question | Answer |
|---|---|
| What is stored? | The text of uploaded documents, split into chunks, with their embeddings |
| Where? | ChromaDB files in the CHROMA_DIR folder, unencrypted, on the server's own disk |
| For how long? | Until deleted. Use DELETE /api/v1/documents/{document_id} |
| Who else sees it? | Groq receives the profile content (without the contact fields) and the retrieved chunks, because the models run there |
| What is never stored? | Request bodies and personal values in logs |

Honest limits: contact details typed inside an experience line still reach the model,
and the full text of an uploaded document is sent when it is needed to answer a
question about it.

Protected endpoints need the header `X-API-Key: <one of the keys in API_KEYS>`.
Requests are limited to 60 per minute per client. Logs are JSON, one line per request,
each carrying the request id that is also returned in the `X-Request-ID` response header.

## Structure
Folders are added phase by phase, only when they are needed.
- app/main.py: FastAPI application, middleware and error handlers
- app/api/: routes and request dependencies (authentication, rate limiting)
- app/core/config.py: settings from environment
- app/core/logging.py: JSON logging with request ids
- app/core/rate_limit.py: fixed window rate limiter
- app/core/guardrails.py: prompt injection patterns and the data boundary
- app/core/metrics.py: in-memory counters behind /api/v1/metrics
- app/agents/: the four agents, their models, prompts and the LangGraph workflow
- app/agents/grounding.py: the deterministic invented fact check
- app/rag/: file reading, chunking, embeddings, ChromaDB storage and the answerer
- ui/: Streamlit app, its API client, theme and the four screens (generate, documents, chat, status)
- .streamlit/config.toml: the fixed light theme and the 5 MB upload limit
- run.bat and run_ui.bat: start the API and the UI
- tests/: automated tests
