# Project — Requirements & Scope

## Purpose

An AI voice agent that **calls and screens BPO hiring candidates in India**, replacing the first round of human phone screens. The agent:

1. Calls candidates from a CSV-uploaded list (outbound).
2. Picks up callbacks on the same number (inbound).
3. Holds a natural English conversation: pitches the role, answers questions, collects qualifying info (experience, CTC, notice period, location, shift preference).
4. After hangup, classifies the candidate as **interested lead / maybe / not interested** with full structured fields (next action, callback time, objections, summary).
5. Persists everything to Postgres so HR can review on a dashboard.

## Stakeholder profile

- **Owner:** Recruiting team / HR ops at a BPO.
- **Primary user:** HR operator using the web dashboard to upload CSV, monitor calls, review qualifications.
- **End user:** BPO candidate receiving the call (English speaker in India).

## Hard requirements

| # | Requirement | Source |
|---|---|---|
| 1 | Inbound + outbound voice calls in India | User specified |
| 2 | English (with Indian accent tolerance) | User specified |
| 3 | CSV upload for candidate list | User specified |
| 4 | Postgres storage on Supabase | User specified |
| 5 | Lead vs not-lead classification | User specified |
| 6 | Trial both voices (A/B) | User specified |
| 7 | Web UI to manage everything | User specified |
| 8 | Open conversation with light scripting | User specified |
| 9 | Monthly budget ≤ ₹15,000 | User specified |
| 10 | Volume: 50 calls/day × ~3 min each | User specified |

## Soft requirements (inferred / agreed)

- Both inbound and outbound on the same Plivo DID.
- Recordings stored for QA review.
- Auto-skip candidates marked `do_not_call`.
- Hard cap on call duration (default 7 min) to prevent runaway costs.
- Job copy (company name, role, salary, shift) configurable via environment vars.
- Logs visible in UI for debugging.

## Out of scope (for v1)

- WhatsApp / SMS follow-ups (planned for v2).
- ATS/CRM auto-sync (HubSpot, Lever, Zoho Recruit) — design accommodates it but not implemented.
- Native non-English languages (Hindi, Tamil, etc.) — possible but adds TTS cost.
- Voice cloning of a real recruiter.
- Auto-scheduling interviews into calendars (Google/Outlook).
- DNCR/TRAI DND list integration (architecture has it; not coded).

## Volume math

```
50 calls/day  × 3 min/call  × 30 days  =  4,500 minutes/month
                                        =  1,500 calls/month
                                        =  18,000 calls/year
                                        =  54,000 minutes/year
```

## Success criteria

- ≥ 80% of calls successfully connect, run, and produce a structured qualification.
- Per-call cost ≤ ₹6 (verified target).
- Total monthly cost ≤ ₹15,000.
- Voice quality acceptable to candidates (no complaints about robot-sounding).
- HR can act on a "hot lead" (high interest_level) within 1 day of the call.
