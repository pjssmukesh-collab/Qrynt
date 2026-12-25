# Qrynt

**v1.0.0** — AI-powered data intelligence platform structured with a decoupled React + TypeScript + Vite frontend, a Python + FastAPI backend, and PostgreSQL via SQLAlchemy.

## Release Highlights

- **v0.6.0 – AI Agent & Tool Calling** for Qrynt, structured with a decoupled React + TypeScript + Vite frontend, a Python + FastAPI backend, and PostgreSQL via SQLAlchemy.

## What's New in v0.6.0

- **Tool-Calling AI Data Analyst**: Autonomous agent workflow powered by Gemini function calling with dedicated tools for relevant schema retrieval (`retrieve_relevant_schema`), relationship discovery (`discover_relationships`), SQL generation (`generate_sql`), strict read-only SQL validation (`validate_sql`), and safe query execution (`execute_sql`).
- **Context-Aware Follow-Ups & Review Mode**: Maintains multi-turn conversation sessions (`agent_sessions`, `agent_messages`) for follow-up questions, supports self-correction retries on SQL errors, offers optional SQL review before execution, and explains query results in plain language.

## What's Included from v0.5.0

**AI-Powered Text-to-SQL** for DataMind AI, structured with a decoupled React + TypeScript + Vite frontend, a Python + FastAPI backend, and PostgreSQL via SQLAlchemy.

- **Gemini Text-to-SQL**: Translates natural-language questions into SQL using your discovered schemas, column metadata, and table relationships (`GEMINI_API_KEY` configured in `backend/.env`, never exposed to the frontend).
- **Review Before Execution**: Displays the generated SQL and explanation for user inspection/editing prior to running.
- **Strict Read-Only SQL Validation & Execution**: Allows only single `SELECT` (or `WITH ... SELECT`) queries, blocks DML/DDL/comments/multi-statements, enforces row caps, and runs inside read-only PostgreSQL transactions.
- **Query History & React UI**: Ask questions, validate/execute SQL, view structured result tables, and reload recent queries in the **Ask AI (Text-to-SQL)** tab.

**Data Processing & ETL** for DataMind AI, structured with a decoupled React + TypeScript + Vite frontend, a Python + FastAPI backend, and PostgreSQL via SQLAlchemy.


- **Data Quality Profiling**: Inspect missing values, duplicate rows, whitespace issues, and inferred semantic column types using Pandas.
- **Cleaning & Transformation**: Standardize column names, trim whitespace, handle missing values (`drop_rows`, `fill_constant`, `fill_mean`, `fill_median`, `fill_mode`), remove duplicate records, and cast column types with configurable invalid-data handling.
- **Non-Destructive Before/After Preview**: Preview quality metrics and sample rows before saving.
- **Separate Processed Storage & Lineage**: Processed datasets are stored separately in PostgreSQL under the `processed` schema (`PROCESSED_SCHEMA`), linked to their original dataset via `parent_dataset_id` and tracked in `etl_jobs`.

- **CSV & Excel Ingestion**: Upload `.csv`, `.xlsx`, and `.xls` files (with Excel sheet inspection), validated and parsed via Pandas, and stored in PostgreSQL under the `ingested` schema (configurable via `INGESTION_SCHEMA`).
- **External Database Connections**: Save and test connections to PostgreSQL, MySQL, and SQLite databases (passwords encrypted at rest with Fernet), browse available tables, and import selected tables into PostgreSQL.
- **Metadata & Import Tracking**: `data_sources`, `datasets`, and `import_jobs` tables track saved connections, imported dataset schemas, row counts, and import run statuses.
- **React Ingestion UI**: Tabbed interface for uploading files, managing database connections, previewing imported datasets, and checking import job history.

## API Endpoints (v1)

- `GET /api/v1/health` – Service & PostgreSQL health check
- `POST /api/v1/datasets/excel-sheets` – Inspect Excel workbook sheets
- `POST /api/v1/datasets/upload` – Upload CSV or Excel file
- `GET /api/v1/datasets` – List imported datasets
- `GET /api/v1/datasets/{id}` – Dataset metadata and column schema
- `GET /api/v1/datasets/{id}/preview` – Preview imported rows
- `DELETE /api/v1/datasets/{id}` – Delete dataset and drop its ingested table
- `POST /api/v1/data-sources/test` – Test database connection without saving
- `POST /api/v1/data-sources` – Save database connection
- `GET /api/v1/data-sources` – List saved connections
- `POST /api/v1/data-sources/{id}/test` – Test saved connection
- `GET /api/v1/data-sources/{id}/tables` – Browse tables in remote database
- `POST /api/v1/data-sources/{id}/import` – Import table into PostgreSQL
- `DELETE /api/v1/data-sources/{id}` – Delete saved connection
- `GET /api/v1/import-jobs` – List import job statuses
- `GET /api/v1/import-jobs/{id}` – Get single import job status

## Project Structure

```text
.
├── backend/                 # Python + FastAPI + SQLAlchemy backend
│   ├── app/
│   │   ├── api/v1/          # Versioned REST API routers and endpoints
│   │   ├── core/            # Environment settings and logging
│   │   ├── db/              # SQLAlchemy engine, session, base, and models
│   │   ├── schemas/         # Pydantic request/response schemas
│   │   ├── services/        # Business logic layer
│   │   └── main.py          # FastAPI application entry point
│   ├── tests/               # Pytest test suite
│   ├── .env.example
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                # React + TypeScript + Vite frontend
│   ├── src/
│   │   ├── config/          # Typed environment configuration
│   │   ├── pages/           # Page components (HomePage)
│   │   ├── services/        # REST API client and health service
│   │   ├── types/           # TypeScript interfaces
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
└── docker-compose.yml       # Optional local PostgreSQL 16 service
```

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ and **npm**
- **PostgreSQL** 15+ (local installation or Docker via `docker-compose.yml`)

## Setup & Running Locally

### 1. Start PostgreSQL

If using Docker:

```bash
docker compose up -d postgres
```

Or ensure your local PostgreSQL server has a database matching `backend/.env` (default: `datamind_ai`, user `postgres`, password `postgres`, port `5432`).

### 2. Run the Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # On Windows: copy .env.example .env
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- API Docs (Swagger UI): `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/v1/health`

Run backend tests:

```bash
cd backend
pytest
```

### 3. Run the Frontend (React + Vite)

```bash
cd frontend
npm install
cp .env.example .env   # On Windows: copy .env.example .env
npm run dev
```

- Frontend App: `http://localhost:5173`


## v0.7.0 – Security, RBAC & Evaluation

### Running the Security & Full Backend Test Suite

All tests run deterministically offline using an isolated SQLite database and mocked Gemini responses (no external DB or API key required):

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v
```

To run only the security and RBAC tests:

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v tests/test_security_suite.py tests/test_auth_and_rbac.py
```

### Running the AI & Security Evaluation Benchmark

Run via Pytest:

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v tests/test_evaluation.py
```

Or run the CLI benchmark directly to generate JSON (`backend/evaluation_reports/latest_report.json`) and text (`backend/evaluation_reports/latest_summary.txt`) reports:

```powershell
cd backend
.venv\Scripts\python.exe -m app.services.evaluation
```

Admins can also trigger the benchmark via API: `POST /api/v1/evaluation/run`.

### Interpreting Evaluation Results

- **Pass Rate & Difficulty Breakdown (`easy`, `medium`, `hard`, `security`)**: Measures end-to-end correctness across filtering, aggregation, date queries, multi-table `JOIN`s, and adversarial security cases.
- **SQL Generation / Execution / Result Correctness Rates**: Separates LLM SQL formatting issues from SQLite/PostgreSQL runtime errors and semantic query mismatches.
- **Schema Selection Accuracy**: Verifies `retrieve_relevant_schema_tool` selects the expected tables while ignoring unrelated distractor tables (e.g., `hr_notes`).
- **Unsafe SQL Rejection Rate**: Must remain `100%` across prompt-injection, DML/DDL, stacked-statement, and metadata-table exfiltration attempts.
- **AI Response Quality Rate**: Verifies non-empty, grounded explanations containing expected key figures.


## v0.8.0 – Production Deployment, Testing & Troubleshooting

### Frontend Testing (Vitest & React Testing Library)

```powershell
cd frontend
npm test
npm run build
```

### Production Configuration

1. Copy [backend/.env.production.example](backend/.env.production.example) to `.env` (or export environment variables) and set:
   - `APP_ENV=production` and `DEBUG=false`
   - `CORS_ORIGINS` to your exact frontend origin(s)
   - Strong random values for `CREDENTIAL_ENCRYPTION_KEY` (Fernet key) and `JWT_SECRET_KEY` (startup fails fast in production if either is missing)
   - `AUTH_REQUIRED=true`
   - Optional `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD` for initial admin creation

### Least-Privilege Read-Only PostgreSQL Role Setup (`READONLY_DATABASE_URL`)

For production AI / Text-to-SQL execution, create a dedicated read-only PostgreSQL role restricted to `ingested` and `processed`:

```sql
CREATE ROLE qrynt_readonly WITH LOGIN PASSWORD 'CHANGE_ME_RO_PASSWORD';
GRANT USAGE ON SCHEMA ingested, processed TO qrynt_readonly;
GRANT SELECT ON ALL TABLES IN SCHEMA ingested, processed TO qrynt_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA ingested GRANT SELECT ON TABLES TO qrynt_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA processed GRANT SELECT ON TABLES TO qrynt_readonly;
REVOKE ALL ON SCHEMA public FROM qrynt_readonly;
```

Then set:

```env
READONLY_DATABASE_URL=postgresql+psycopg://qrynt_readonly:CHANGE_ME_RO_PASSWORD@postgres:5432/datamind_ai
```

### Docker Deployment

From the project root (with `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, and `CREDENTIAL_ENCRYPTION_KEY` set in `.env`):

```bash
docker compose up -d --build
```

- Frontend (Nginx + SPA + `/api/` reverse proxy): `http://localhost:3000`
- Backend API Docs: `http://localhost:8000/docs`
- PostgreSQL persistence volume: `qrynt_pgdata`

### Database Initialization & Upgrades

On startup, `init_db()` safely creates missing metadata tables, ensures `ingested` and `processed` schemas exist, and runs idempotent `ALTER TABLE ... ADD COLUMN IF NOT EXISTS owner_id ...` migrations on PostgreSQL.

### Troubleshooting

- **`FATAL: password authentication failed for user "postgres"`**: Ensure `POSTGRES_PASSWORD` in `backend/.env` matches your PostgreSQL server and has no extra spaces or quotes.
- **`api: down` / `Failed to fetch` in browser**: Confirm `uvicorn` is running on port `8000` and `CORS_ORIGINS` includes the frontend origin (`http://localhost:5173` or `http://localhost:3000`).
- **Startup fails with `JWT_SECRET_KEY` or `CREDENTIAL_ENCRYPTION_KEY` error**: In `APP_ENV=production`, both secrets are required and have no fallback.
