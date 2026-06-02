# Supabase

## Why

- Postgres-as-a-service (we love Postgres).
- Generous free tier covers MVP volume.
- Built-in Auth, RLS, Realtime — useful when we add multi-tenant.
- Web SQL editor, table editor, storage in one console.

## Account

- Console: https://supabase.com
- Free tier limits: 500 MB DB, 1 GB storage, 2 GB egress, 50k MAU. Plenty for 1,500 calls/month.

## Credentials

| Var | Source |
|---|---|
| `SUPABASE_URL` | Project Settings → API → URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Project Settings → API → service_role (secret!) |
| `SUPABASE_ANON_KEY` | Project Settings → API → anon public (used by frontend if we add direct queries) |

## Schema

Migration files: `supabase/migrations/001_init.sql` (initial), `002_plivo_to_vapi.sql` (Plivo→Vapi column rename, idempotent).

| Table | Purpose |
|---|---|
| `candidates` | One row per uploaded candidate. Fields: name, phone, email, current_company, experience_years, expected_ctc, notice_period, location, shift_preference, source, status (`new`/`contacted`/`interested`/`not_interested`/`do_not_call`), tags, voice_preference (`smallest`/`aura`), created_at |
| `calls` | One row per call attempt. Fields: candidate_id, vapi_call_id (was plivo_call_uuid pre-Decision 14), direction (`inbound`/`outbound`), status, started_at, answered_at, ended_at, duration_seconds, recording_url, voice_provider, hangup_cause, cost_inr, error |
| `transcripts` | One row per utterance. Fields: call_id, role (`agent`/`candidate`), text, timestamp, confidence |
| `lead_qualifications` | One row per qualified call. Fields: call_id, candidate_id, is_lead, interest_level, next_action, callback_time, objections, summary, plus extracted fields (experience_years, expected_ctc, notice_period, current_location, shift_preference) |
| `call_batches` | Bulk-call jobs. Fields: name, total, completed, failed, voice, scheduled_at, status |
| `call_batch_items` | Join table candidate ↔ batch with per-item status |
| `v_daily_call_stats` (view) | Aggregated KPIs by day for the dashboard |

## Indexes

- `candidates(phone)` unique
- `calls(candidate_id, started_at desc)`
- `transcripts(call_id, timestamp)`
- `lead_qualifications(is_lead, interest_level)`

## Setup

1. Create project at https://supabase.com.
2. Open SQL Editor.
3. Paste contents of `supabase/migrations/001_init.sql`.
4. Run.
5. Verify all tables in Table Editor.
6. Copy URL + service_role key into `.env`.

## Client usage

```python
from src.db import supabase

sb = supabase()
sb.table("candidates").insert({...}).execute()
sb.table("calls").select("*").eq("status", "ringing").execute()
```

The `supabase()` function is `@lru_cache`d and raises `HTTPException(503)` if keys aren't configured — so the server still boots without Supabase.

## RLS (Row-Level Security)

Currently **disabled** — service_role key bypasses RLS anyway. When we add a frontend that queries Supabase directly, we'll enable RLS with policies like:

```sql
ALTER TABLE candidates ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON candidates
  USING (tenant_id = auth.jwt() ->> 'tenant_id');
```

## Backups

Free tier: 7-day point-in-time recovery on Pro plan only.
For paranoia, weekly `pg_dump` to S3 via cron.

## Pricing

| Tier | Price | DB | Egress |
|---|---:|---:|---:|
| Free | ₹0 | 500 MB | 2 GB/mo |
| Pro | ~$25/mo | 8 GB | 50 GB/mo |
| Team | $599/mo | 100 GB | 250 GB/mo |

For our 1,500 calls/mo with avg 20 transcript rows each = 30k rows/mo. Free tier handles us until ~20k calls/mo at which point upgrade to Pro.

## Migrations strategy

Add a new file to `supabase/migrations/` named `00X_description.sql`. Apply manually via SQL editor. Track applied versions in a `_migrations` table when scaling beyond solo dev.

## Gotchas

| Gotcha | Note |
|---|---|
| service_role key bypasses RLS | Treat as the most sensitive secret. Never ship to frontend. |
| Connection pooling required at scale | Use Supabase's built-in PgBouncer (port 6543) for serverless / HTTP backends |
| Realtime is opt-in per table | Enable via Database → Replication if we want live transcript updates |
| Free tier pauses after 1 week of inactivity | Hit any endpoint to keep alive |
