# AyurSutra — Hospital Management System

> **Phase 0: Foundation · Work Package 0.1 (WP0.1)**
> Source of truth: `PRD_Phase_0.md` / `AyurSutra PRD — Phase 0 Foundation.md`

AyurSutra is a resilient, LAN-first Hospital Information System engineered for Ayurvedic hospitals and Panchakarma clinics.

---

## 1. Directory Structure

```text
ayursutra/
├── backend/                  # FastAPI Application (Python 3.12, Pydantic v2, SQLAlchemy 2)
│   ├── app/
│   │   ├── api/v1/           # Versioned API routes (/api/v1/health)
│   │   ├── core/             # Configuration & environment settings
│   │   └── main.py           # Application entrypoint & Request ID middleware
│   ├── tests/                # Automated Pytest suite
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── ai_service/               # Isolated AI Service Shell (FastAPI, internal network)
│   ├── app/
│   │   ├── core/             # Configuration
│   │   └── main.py           # Endpoints: /health, /models, /predict
│   ├── tests/                # Pytest suite
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                 # Frontend Web Application (React, TypeScript, Vite, Tailwind)
│   ├── src/                  # React components & UI
│   ├── tests/                # Vitest unit tests
│   ├── Dockerfile
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── db/                       # PostgreSQL 16 Database Assets
│   └── init/
│       └── 01-init-extensions.sql # Core extensions (pgvector, btree_gist, etc.)
├── deploy/                   # Deployment assets and container configurations
├── docs/                     # Architecture & technical documentation
├── scripts/                  # Automated verification & test pipeline runners
│   ├── run_pipeline.py       # Cross-platform Python pipeline runner
│   ├── pipeline.ps1          # PowerShell pipeline runner
│   └── pipeline.sh           # Bash pipeline runner
├── .github/workflows/ci.yml  # Continuous Integration workflow
├── docker-compose.yml        # Docker Compose configuration (project: ayursutra)
├── .env.example              # Sample environment template
└── README.md
```

---

## 2. Port Allocations & Machine Bindings

Configured centrally in `.env`:

| Service | Container Port | Host Port | Host Binding | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **PostgreSQL 16** | `5432` | `5439` | `127.0.0.1` | Relational store + vector search |
| **Backend API** | `4100` | `4100` | `0.0.0.0` | FastAPI core API (`/api/v1`) |
| **Frontend UI** | `5179` | `5179` | `0.0.0.0` | React + TypeScript + Vite |
| **AI Service Shell** | `8100` | `8100` | `127.0.0.1` | Isolated container (no egress) |

> **Privacy & Security Note**: PostgreSQL (`5439`) and AI Service (`8100`) are explicitly bound to `127.0.0.1` to block unintended LAN exposure.

---

## 3. Quick Start (One Command)

### 3.1 Initialize Environment

Copy `.env.example` to `.env` if not already present:
```bash
cp .env.example .env
```

### 3.2 Start All Services

Run one command with Docker Compose:
```bash
docker compose up -d --build
```

### 3.3 Verify Running Containers

```bash
docker compose ps
```

### 3.4 Access the Applications

- **Frontend Application**: [http://localhost:5179](http://localhost:5179)
- **Backend API Docs (Swagger)**: [http://localhost:4100/api/v1/docs](http://localhost:4100/api/v1/docs)
- **Backend Health Check**: [http://localhost:4100/health](http://localhost:4100/health) or [http://localhost:4100/api/v1/health](http://localhost:4100/api/v1/health)
- **AI Service Health Check**: [http://127.0.0.1:8100/health](http://127.0.0.1:8100/health)
- **AI Service Model Registry**: [http://127.0.0.1:8100/models](http://127.0.0.1:8100/models) (returns `"no model enabled"`)

---

## 4. Lint, Type-Check & Test Pipeline

To run the complete continuous verification pipeline across Backend, AI Service, and Frontend:

```bash
python scripts/run_pipeline.py
```

Or on PowerShell:
```powershell
.\scripts\pipeline.ps1
```

Or on Linux/macOS:
```bash
./scripts/pipeline.sh
```

### Individual Service Checks

- **Backend**:
  ```bash
  ruff check backend
  ruff format --check backend
  mypy backend
  pytest backend/tests
  ```

- **AI Service**:
  ```bash
  ruff check ai_service
  ruff format --check ai_service
  mypy ai_service
  pytest ai_service/tests
  ```

- **Frontend**:
  ```bash
  cd frontend
  npm run lint
  npm run type-check
  npm run test
  ```

---

## 5. Phase 0 Rule Compliance (Section 12)

- **One package at a time**: WP0.1 completed and verified.
- **No invented clinical data**: Clinical codes & translations deferred to KLE domain files.
- **Zero runtime CDN / internet dependencies**: All styles, fonts, and assets bundled locally.
- **Strict Network Isolation**: AI container isolated from external network egress.
- **Standardized API Envelope**: Base path `/api/v1`, `X-Request-ID` attached to all requests and responses, timestamps in `Asia/Kolkata` (`+05:30`).
