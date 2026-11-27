# AyurSutra Deployment Assets

This directory contains container definitions, web server configurations, and deployment playbooks for AyurSutra.

## Environments (PRD Section 6.1, P0-ENV-2)
- **dev**: Local workstation (laptop / PC)
- **staging**: Spare PC on a test LAN
- **production**: Dedicated hospital on-premise server

All runtime deployment is driven via Docker Compose (`docker-compose.yml`) using environment variables from `.env`.
