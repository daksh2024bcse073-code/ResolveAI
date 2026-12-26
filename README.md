# ResolveAI · Multi-tenant customer support

A team can publish help articles, answer questions with cited passages and hand the same question to a human agent. Customers can follow a private ticket thread and rate the resolution. Staff can monitor response times and workload.

**[Docker deployment and CI/CD guide](DEPLOYMENT.md)** · [Portfolio demo script](DEMO.md)

## Architecture

```mermaid
flowchart LR
  UI[React + TypeScript] <-->|HTTP and WebSockets| API[Python FastAPI]
  API <-->|SQLAlchemy| DB[(PostgreSQL + pgvector)]
  API <-->|Live notifications| Redis[(Redis)]
  API --> ML[MiniLM on CPU]
  ML --> DB
  API -. Optional generation .-> Gemini
```

FastAPI support desk with React, SQLAlchemy Core, Alembic and local MiniLM retrieval. The ZIP includes compiled frontend assets, model weights and tokenizer. Use Python 3.12 and a modern x86-64 CPU. No GPU, Node installation or AI account is required for the local demo. Install dependencies online once. Use fictional data and trusted documents. Keep this prototype on localhost.

## Run locally
Extract the ZIP, enter ResolveAI and open a terminal there. For Windows PowerShell run

    py -3.12 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    .venv\Scripts\python.exe -m uvicorn app:app

For Linux or macOS run

    python3.12 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python -m uvicorn app:app

Visit http://127.0.0.1:8000 and http://127.0.0.1:8000/docs. Stop with Ctrl+C.

## Upgrade from Phase 2, 5 or 7
Stop the old app. Save a backup of resolve.db, then copy your SQLite database into the new ResolveAI directory before starting. Leave DATABASE_URL unset. Alembic runs at startup. Phase 5 workspaces are preserved. The Phase 2 upgrade places existing accounts, tickets and articles in Northstar. The app embeds old articles and retains passwords and roles. Sign in again. Roll back by restoring the backup with the original code. Direct Phase 1 upgrades are unsupported.

## PostgreSQL with pgvector
SQLite is the lightweight default. PostgreSQL uses native vector(384) columns and cosine distance. Switching databases starts with separate data. This package does not transfer SQLite data into PostgreSQL.

With Docker Compose v2 and dependencies installed, use these PowerShell commands in place of the uvicorn command above. Keep the same password for an existing volume. Generate and save a private URL-safe password using a password manager.

    $env:RESOLVE_PG_PASSWORD = Read-Host "Local database password (letters and digits only)"
    docker compose up -d --wait db
    $env:DATABASE_URL = "postgresql+psycopg://postgres:$($env:RESOLVE_PG_PASSWORD)@127.0.0.1:5435/resolve"
    .venv\Scripts\python.exe -m uvicorn app:app

On a POSIX shell export RESOLVE_PG_PASSWORD first, then run

    docker compose up -d --wait db
    export DATABASE_URL="postgresql+psycopg://postgres:${RESOLVE_PG_PASSWORD}@127.0.0.1:5435/resolve"
    .venv/bin/python -m uvicorn app:app

Use docker compose stop to stop the database. For an existing PostgreSQL server use an empty dedicated database with the vector extension available. Run one app process for automatic migrations. The included local Compose configuration uses the database bootstrap account. Use least-privilege database roles before deployment.

## Demo walkthrough
1. Select Create account and name your workspace. The creator is admin. Each new workspace contains fictional sample tickets and help articles.
2. Open Manage team to copy the private join code. In another browser profile choose Join an existing workspace with a different email. Each account belongs to one organization. Anyone with its reusable code can join as a customer and read all articles. Only admins can see the code, promote customers to agents or manage documents. Reload after role changes.
3. In Knowledge base upload a TXT file containing “Orchid cancellation requests must arrive within 17 days.” PDF and DOCX are also supported. File limits are 5 MB, 100,000 characters and 60 PDF pages. Scans need OCR before upload. Extracted text and vectors are stored. Indexing is synchronous and may take a while. Delete removes the source and its passages. Reindex regenerates vectors from saved text.
4. In Ask support try “What is the Orchid cancellation deadline?” Expand the citation. Ask a follow-up or send the question to an agent. Follow-ups include the preceding question. Browser history is temporary. Customers see only their own tickets. Staff can update tickets within their workspace. Open the same ticket in both profiles to chat live.
5. Create another workspace with a fresh email. The first organization's documents, members and tickets should be absent.

## Retrieval and generation
The app splits text into overlapping 105-word windows, embeds each with the bundled Apache-licensed MiniLM model and ranks candidate passages by cosine similarity and word overlap. SQLite computes similarity in Python. PostgreSQL selects up to 25 nearest passages within the organization. Both return up to three passages. Thresholds are heuristic. The local answer quotes the best match. Weak matches can trigger agent escalation. English text works best. Review sources for accuracy.

Optional generation uses GEMINI_API_KEY from the server environment and GEMINI_MODEL (default gemini-2.5-flash). Enabling it sends the question, follow-up context and retrieved passages to Google. Check provider terms, eligibility, cost and privacy first. Never commit keys. The app checks returned source numbers and falls back to excerpts on API errors. Source references do not guarantee factual accuracy. The tests simulate Gemini.

## Engineering notes
Run python -m pytest in the activated environment. Tests default to temporary SQLite files. TEST_DB is only for one test at a time against a fresh disposable PostgreSQL database. Never use existing data for TEST_DB. For frontend changes use Node 22.12+, npm ci and npm run build.

Passwords use Argon2id. Sessions use one-hour HttpOnly SameSite Strict JWT cookies and revocable database records. Set a private random RESOLVE_SECRET of at least 32 bytes for a stable signing key across restarts. Set RESOLVE_HTTPS=1 when serving over HTTPS. Before public use add email verification, rate limits, invite expiry, upload isolation, request size enforcement at the proxy, and tenant-specific authorization review. This is a local portfolio prototype.

## Phase 6 · Live support
Install the updated requirements even if you already ran Phase 5. Back up PostgreSQL before connecting the new version to the same DATABASE_URL. Startup migration 002 adds messages, question statistics and ticket fields. Old replies remain visible. Old tickets lack historical resolution timestamps.

Open the same customer-created ticket in two browser profiles, one signed in as staff and one as the customer. The customer's question is the start of the conversation. Chat messages are saved by HTTP. Authenticated WebSockets deliver change events, typing and presence. The client then fetches authorized data. The inbox shows unread counts. Any staff member reading a message marks it seen for the staff side. Staff can change status directly. Customers can rate a resolved ticket. A new customer message reopens it and clears the old rating.

By default one process handles events in memory. For Redis Pub/Sub set RESOLVE_PG_PASSWORD as in the PostgreSQL instructions so Compose can parse the file. Run docker compose up -d redis and set REDIS_URL to redis://127.0.0.1:6379/0 before starting the app. Use a dedicated Redis service and a common RESOLVE_SECRET and database for multiple processes. Keep Redis local. The message history survives a Redis restart. Transient presence and typing events may be missed during disconnections.

## Phase 7 · Analytics
Admins and agents can select 7, 14 or 30 calendar days in UTC. Reports update every ten seconds. They include sample data and count tickets by creation date and current status. Average response uses the first staff message. Average resolution uses the latest transition to resolved. Reopened tickets no longer count as resolved. Satisfaction is the mean of current 1–5 ratings. Agent counts are attributed to the resolving user. Categories are keyword estimates.

Assistant analytics store question text and show the five most frequent questions to staff. Avoid sensitive data. Helpful votes are explicit feedback. They do not establish that an issue was resolved. Gemini token totals only include reported usage on successful generated replies. Set TOKEN_USD_PER_MILLION to a numeric blended rate before launch to see a rough USD estimate. This excludes failed calls and is not a billing statement.
