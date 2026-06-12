# Local setup — run before `start`

One-time steps to prepare your machine **before** using the launcher scripts. For accounts, API keys, Supabase migrations, and Vapi wiring, see the full guide at [`../SETUP.md`](../SETUP.md).

**Automated setup (recommended):**

```bash
# macOS / Linux
./scripts/unix/setup.sh

# Windows (PowerShell)
.\scripts\windows\setup.ps1
```

The scripts copy `.env.example` → `.env` (if missing), create `backend/.venv`, run `pip install`, and `npm install`. Supabase migrations must still be applied manually in the dashboard (Tier 2+).

---

## Prerequisites

| Tool | Minimum | Notes |
|---|---|---|
| Python | 3.11+ | Backend API |
| Node.js | 20+ | Dashboard (Next.js) |
| npm | 10+ | Bundled with Node |
| Git | any | Clone the repo |

**macOS / Linux only:** `lsof` (usually pre-installed) — used by `stop.sh` to free ports.

**Windows only:** PowerShell 5.1+ (built into Windows 10/11).

---

## 1. Clone and configure environment

From the project root:

```bash
./scripts/unix/setup.sh          # macOS / Linux — copies .env, installs deps
# or
.\scripts\windows\setup.ps1      # Windows
```

Or manually:

```bash
cp .env.example .env
```

Edit `.env` with your keys. Minimum to boot the UI:

| Tier | Keys | Unlocks |
|---|---|---|
| 0 | none | Servers start; most API calls return 503 |
| 1 | `GOOGLE_API_KEY` | Qualifier, browser chat, `/transcribe` |
| 2 | + Supabase trio | CSV upload, candidates, call history |
| 3 | + Twilio + Deepgram + Smallest | Real phone calls (custom Pipecat pipeline) |

See `.env.example` for the full list and comments.

---

## 2. Database (Tier 2+)

In Supabase → **SQL editor**, run:

1. `supabase/migrations/001_init.sql`
2. `supabase/migrations/002_plivo_to_vapi.sql` (safe on fresh DB)

Skip this if you only want Tier 0–1 (no persistence).

---

## 3. Backend virtualenv

Skip this section if you already ran `setup.sh` / `setup.ps1`.

### macOS / Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cd ..
```

### Windows (PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd ..
```

The start scripts expect the venv at `backend/.venv`. Override with `BACKEND_VENV=<name>` on macOS/Linux if needed.

---

## 4. Frontend dependencies

Skip this section if you already ran `setup.sh` / `setup.ps1`.

```bash
cd frontend
npm install
cd ..
```

---

## 5. Verify (optional but recommended)

From the project root:

```bash
# Backend imports cleanly
cd backend && source .venv/bin/activate   # Windows: .\.venv\Scripts\Activate.ps1
python -c "from src.main import app; print('backend OK', len(app.routes))"
cd ..

# Frontend type-check (optional)
cd frontend && npx tsc --noEmit && cd ..
```

Start the backend manually once and hit the health endpoint:

```bash
curl http://localhost:8000/health
# {"status":"ok"}
```

Stop it before using the launcher scripts, or run `./scripts/unix/stop.sh` / `.\scripts\windows\stop.ps1` first.

---

## 6. Start the stack

You're ready. From the **project root**:

### macOS / Linux

```bash
./scripts/unix/start.sh
```

Other commands:

```bash
./scripts/unix/stop.sh
./scripts/unix/restart.sh
```

Logs: `logs/backend.log`, `logs/frontend.log`  
PIDs: `.run/backend.pid`, `.run/frontend.pid`

### Windows (PowerShell)

```powershell
.\scripts\windows\start.ps1
```

Other commands:

```powershell
.\scripts\windows\stop.ps1
.\scripts\windows\restart.ps1
```

Custom ports:

```powershell
.\scripts\windows\start.ps1 -BackendPort 8001 -FrontendPort 3001
```

```bash
BACKEND_PORT=8001 FRONTEND_PORT=3001 ./scripts/unix/start.sh
```

Open **http://localhost:3000** when both services are up.

---

## Quick checklist

Run through this before your first `./scripts/unix/start.sh` or `.\scripts\windows\start.ps1`:

- [ ] `.env` copied from `.env.example` and filled in for your target tier
- [ ] Supabase migrations applied (Tier 2+)
- [ ] `backend/.venv` created and `pip install -r requirements.txt` succeeded
- [ ] `frontend/node_modules` exists (`npm install` done)
- [ ] Ports **8000** (backend) and **3000** (frontend) are free

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `[backend] venv missing` | Repeat step 3 |
| `[frontend] node_modules missing` | Repeat step 4 |
| Port already in use | Run `stop.sh` / `stop.ps1`, or kill the process on 8000/3000 |
| Backend starts but dashboard empty / 503 | Tier 2 Supabase keys missing in `.env` |
| Live calls fail | Tier 3 Twilio/Deepgram/Smallest keys + public webhook URL — see [`../SETUP.md`](../SETUP.md) §3–8 |

For deeper troubleshooting, see [`../knowledge_base/08-troubleshooting.md`](../knowledge_base/08-troubleshooting.md).
