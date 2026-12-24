# DataMind AI

Initial project foundation for **DataMind AI**, structured with a decoupled React + TypeScript + Vite frontend, a Python + FastAPI backend, and PostgreSQL via SQLAlchemy.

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
