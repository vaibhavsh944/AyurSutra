# AyurSutra Hospital Deployment & Handover Guide

## 1. Current Verification Mode (Easy Login Active)
The system is currently configured for **final pre-handover verification**:
- `APP_MODE=DEMO` — **Fast Switch User** is enabled in the Staff Portal (`http://localhost:5179`) so you can verify Reception, Doctor, Panchakarma Supervisor, Therapist, Dietician, Nurse, and Admin workflows quickly.
- **Instant Hospital OTP** is enabled in the Patient Portal (`http://localhost:5180`) for local/hospital Wi-Fi testing without external SMS charges.
- All API calls use relative `/api/v1` and `/api/v1/patient-app` paths proxied to the backend, so the app works across any hospital LAN IP or domain name without hardcoded `localhost:4100` links.

---

## 2. Switching to Live Hospital Production Mode
When you are ready to hand the system over to the hospital for live patient operations, update your `.env` (or `docker-compose.yml` environment variables) as follows:

```env
# 1. Disable Easy Login / Fast Switch User & Demo OTP hints
APP_MODE=PRODUCTION
ENVIRONMENT=production

# 2. Set strong, unique secrets (never use default development keys)
SECRET_KEY=<generate-a-64-char-random-secret>
POSTGRES_PASSWORD=<strong-database-password>

# 3. Restrict CORS to your hospital domain / LAN origin(s)
CORS_ORIGINS=["https://hospital.example.com","http://192.168.1.10:5179","http://192.168.1.10:5180"]
```

### Post-Switch Checklist
1. **Rebuild and restart containers:**
   ```bash
   docker compose up -d --build
   ```
2. **Verify Easy Login is disabled:**
   - Open the Staff Portal and confirm the **Fast Switch User** button is no longer shown.
   - Staff must log in with their personal Staff ID and PIN/password.
3. **Rotate default Admin & Staff PINs:**
   - Log in as Administrator → **Staff Accounts** → reset all initial staff PINs/passwords before staff begin using the system.
4. **Configure Hospital Rooms & Therapists:**
   - In **Panchakarma Supervisor** → **Rooms & Therapists**, verify room names, washroom types, and therapist qualifications/shifts match the physical hospital.
5. **Database Backups:**
   - Schedule daily automated `pg_dump` backups of the PostgreSQL database volume.
