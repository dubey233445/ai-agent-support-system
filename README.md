# CivilSync Customer Support Assistant

A local teaching demo of a multi-agent customer support app. It combines a FastAPI chat UI, a LangGraph workflow, PostgreSQL, Pinecone, OpenRouter, and NeMo Guardrails.

## Features

- Answer order status questions using sample orders stored in PostgreSQL.
- Retrieve company policies from Pinecone.
- Store conversation history and thread-specific customer facts.
- Route refund requests through a human approval step. Approvals update the demo database; they do not issue real payments.
- Apply deterministic input checks and a NeMo Guardrails input classifier.
- Optionally instrument agent activity with GlassFlow Rius.

## Architecture

```text
Browser
  -> FastAPI (/api/chat)
  -> Input checks and NeMo Guardrails
  -> LangGraph supervisor
       -> PostgreSQL for orders, history, facts, events, and checkpoints
       -> OpenRouter for chat and embeddings
       -> Pinecone for policy retrieval and semantic memory
  -> Response or human refund approval
```

The current chat and embedding integrations use OpenRouter. PostgreSQL stores transactional data and LangGraph checkpoints; Pinecone stores policy and customer-memory vectors.

## Requirements

- Python 3.10 or newer
- A reachable PostgreSQL database
- An OpenRouter API key
- A Pinecone API key and a Pinecone project

The app needs internet access to call OpenRouter and Pinecone. Create the PostgreSQL database before starting the app; the app creates its tables and seeds the sample data at startup.

## Setup on Windows

Run these commands from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a `.env` file in the project root:

```dotenv
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/civilsync_support

OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_CHAT_MODEL=openrouter/free
OPENROUTER_EMBED_MODEL=baai/bge-m3

PINECONE_API_KEY=your_pinecone_api_key
PINECONE_INDEX=enterprise-multi-agent
PINECONE_CLOUD=aws
PINECONE_REGION=us-east-1

ENABLE_NEMO=true
```

Replace the example database URL and API keys with your own values. For hosted PostgreSQL providers that require TLS, use the provider's connection string (often with `sslmode=require`). URL-encode special characters in database passwords.

`baai/bge-m3` produces 1024-dimensional vectors, matching the dimension configured by this project. The Pinecone index name must contain only lowercase ASCII letters, digits, and hyphens.

Settings can also be supplied as environment variables. Environment variables take precedence over values in `.env`. The settings loader looks for `.env` relative to the current working directory, so run commands from the project root.

### Optional settings

```dotenv
RIUS_API_KEY=your_rius_api_key
RIUS_SERVICE_NAME=qJDEG
RIUS_CAPTURE_CONTENT=false
```

Rius instrumentation is initialized only when `RIUS_API_KEY` is set. NeMo Guardrails is enabled by default; set `ENABLE_NEMO=false` to disable its classifier check.

## Run the application

Start the development server from the project root:

```powershell
python -m uvicorn app.main:app --reload
```

Open:

- Chat UI: <http://127.0.0.1:8000/>
- Interactive API docs: <http://127.0.0.1:8000/docs>
- Health check: <http://127.0.0.1:8000/api/health>

At startup, the app initializes PostgreSQL tables/checkpoints, loads sample orders and policies, and creates the configured Pinecone index if it does not exist.

## Try the chat

Enter an order-related question in the browser, for example:

```text
Where is order ORD-1002?
```

Or send a request from PowerShell:

```powershell
$body = @{ question = "Where is order ORD-1002?" } | ConvertTo-Json
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8000/api/chat" `
  -Method Post `
  -ContentType "application/json" `
  -Body $body
```

The response includes a `thread_id`. Keep it to continue the same conversation or to resolve a pending approval.

To run the standalone OpenRouter smoke test:

```powershell
python test.py
```

This sends a test prompt to the configured OpenRouter chat model.

## Automated tests and retrieval evaluation

Install the project dependencies, including pytest, then run the isolated API and retrieval-metric tests:

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

The API tests use FastAPI `TestClient` and replace database, workflow, and cloud-facing calls with fakes; they do not require live credentials or modify external services.

The labeled policy-question set is in `tests/data/policy_questions.json`. To evaluate the currently configured Pinecone index using its stored policy vectors and the configured embedding model, run:

```powershell
python -m scripts.evaluate_retrieval
```

The evaluator reports macro-averaged Recall@4 and mean reciprocal rank (MRR), plus per-question rankings. It makes embedding and Pinecone query requests, so it requires valid OpenRouter and Pinecone credentials and seeded policy vectors.

### Measured baseline (2026-12-25)

| Check | Result | Measurement notes |
|---|---:|---|
| API route coverage | 10 of 10 routes | TestClient tests exercise the UI route and all 9 `/api` routes. External services and database calls are mocked; this is not a live end-to-end test. |
| Automated tests | 18 passed | `python -m pytest -q`; includes API behavior and retrieval-metric tests. |
| `/` latency | 2.2 ms median | 10 local HTTP requests measured after one warm-up. |
| `/api/health` latency | 2.4 ms median | 10 local HTTP requests measured after one warm-up. |
| `/api/orders` latency | 2,279 ms median | 10 local HTTP requests measured after one warm-up. |
| `/api/knowledge` latency | 2,263 ms median | 10 local HTTP requests measured after one warm-up. |
| Policy retrieval Recall@4 | 0.9688 (96.88%) | Live Pinecone/OpenRouter evaluation over 16 labeled questions. |
| Policy retrieval MRR | 1.0000 | Live Pinecone/OpenRouter evaluation; each query's first relevant document ranked first. |

A separate `cProfile` run of the route handlers measured `/api/orders` at 2,356 ms median and `/api/knowledge` at 2,288 ms median over 5 calls. In both profiles, PostgreSQL connection setup took about 1,550 ms and query execution about 490–520 ms. This indicates database connection/network overhead dominates these endpoints. Results are a local baseline, not a production performance guarantee; latency varies with database location, network, and service load.

The retrieval evaluation missed one of two labeled documents for the question "What should I do if my package is lost in transit?": it retrieved the shipping policy but not the refund policy. The 16-question dataset is a small initial benchmark; add representative questions and reviewed relevant-document labels before treating these scores as a general quality measure.

## API routes

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/` | Serve the chat interface |
| `GET` | `/api/health` | Report startup readiness and the configured Pinecone index/namespace |
| `GET` | `/api/orders` | List sample orders |
| `GET` | `/api/knowledge` | List policy documents |
| `POST` | `/api/chat` | Send a message to the support workflow |
| `POST` | `/api/approve` | Approve or reject a pending refund request |
| `GET` | `/api/events/{thread_id}` | Get workflow events for a conversation |
| `GET` | `/api/history/{thread_id}` | Get saved messages for a conversation |
| `GET` | `/api/memory/{thread_id}` | Get stored facts for a conversation |
| `GET` | `/api/refund-requests/{thread_id}` | Get refund requests for a conversation |

## Project layout

```text
app/
  agents/workflow.py       LangGraph routing and agent nodes
  services/                LLM, memory, facts, and guardrail integrations
  static/                  Browser JavaScript and CSS
  templates/               Chat page
  config.py                Environment-backed settings
  db.py                    PostgreSQL schema, seed data, and queries
  main.py                  FastAPI app and API routes
data/
  orders.json              Sample order records
  policies.json            Sample support policies
rails/
  config.yml               NeMo Guardrails model and input-rail settings
  rails.co                 Guardrail flow definitions
```

See the [implementation guide](doc/Enterprise_Multi_Agent_Implementation_Order.md) and [system overview](doc/Enterprise_Multi_Agent_Customer_Support_Doc.md) for additional project background.

## Troubleshooting

- **`DATABASE_URL is required`**: Set `DATABASE_URL` in the project-root `.env` or process environment, and verify PostgreSQL is reachable.
- **`OPENROUTER_API_KEY is required`**: Add a valid OpenRouter key to `.env`. It is used by chat, embeddings, and the NeMo classifier.
- **Pinecone rejects the index name**: Use only lowercase letters, digits, and hyphens, for example `enterprise-multi-agent`.
- **Embedding model is unavailable/degraded**: Select an available OpenRouter embedding model that returns 1024 dimensions, such as `baai/bge-m3`.
- **The UI looks blank after a change**: Hard-refresh the page with `Ctrl+F5` and check the server terminal for startup errors.

## Security notes

This is a local teaching demo, not a production-ready public service. Several order, memory, event, and refund-request routes do not implement authentication or authorization. Do not expose the app publicly without adding appropriate access controls, deployment hardening, and secret management. Never commit `.env` or share its contents.
