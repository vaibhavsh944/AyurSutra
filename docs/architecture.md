# AyurSutra Architecture — Phase 0 Foundation

## Overview
AyurSutra is a LAN-first Hospital Information System engineered for Ayurvedic hospitals and Panchakarma clinics.

## Core Services (WP0.1)
1. **Frontend**: React + TypeScript + Vite + Tailwind CSS. Served on port `5179`.
2. **Backend**: Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2. Exposed on port `4100`. Base path `/api/v1`.
3. **Database**: PostgreSQL 16 with pgvector & btree_gist extensions. Bound to `127.0.0.1:5439`.
4. **AI Service**: Isolated Python FastAPI container on port `8100`, bound to `127.0.0.1`. Internal Docker network with no internet egress.

## Networking & Privacy Constraints
- **Zero Runtime CDN**: All assets, scripts, stylesheets, and fonts are bundled within the app.
- **Zero External AI Routing**: The AI service runs on an internal network disconnected from public internet routing.
- **Envelope Standardization**: Every API response carries `X-Request-ID` and ISO 8601 timestamps in `Asia/Kolkata` (+05:30).
