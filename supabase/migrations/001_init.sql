-- ─────────────────────────────────────────────────────────────
-- AI Calling Agent — initial schema
-- Run this in Supabase SQL editor (or via psql $DATABASE_URL).
-- ─────────────────────────────────────────────────────────────

create extension if not exists "uuid-ossp";
create extension if not exists "pgcrypto";

-- ── candidates ────────────────────────────────────────────────
create table if not exists candidates (
    id                uuid primary key default uuid_generate_v4(),
    name              text not null,
    phone             text not null unique,
    email             text,
    experience_years  numeric,
    current_role      text,
    source            text,
    notes             text,
    tags              text[] default '{}',
    status            text not null default 'new'
        check (status in ('new','queued','calling','called','do_not_call','invalid')),
    last_called_at    timestamptz,
    call_attempts     int not null default 0,
    created_at        timestamptz not null default now(),
    updated_at        timestamptz not null default now()
);

create index if not exists idx_candidates_status on candidates(status);
create index if not exists idx_candidates_phone on candidates(phone);

-- ── calls ─────────────────────────────────────────────────────
create table if not exists calls (
    id                  uuid primary key default uuid_generate_v4(),
    candidate_id        uuid references candidates(id) on delete cascade,
    plivo_call_uuid     text unique,
    direction           text not null check (direction in ('outbound','inbound')),
    from_number         text,
    to_number           text,
    status              text not null default 'initiated'
        check (status in ('initiated','ringing','in_progress','completed','failed','no_answer','busy','voicemail','canceled')),
    voice_provider      text not null default 'smallest'
        check (voice_provider in ('smallest','deepgram')),
    voice_id            text,
    started_at          timestamptz,
    answered_at         timestamptz,
    ended_at            timestamptz,
    duration_seconds    int,
    hangup_cause        text,
    recording_url       text,
    cost_inr            numeric,
    error               text,
    created_at          timestamptz not null default now()
);

create index if not exists idx_calls_candidate on calls(candidate_id);
create index if not exists idx_calls_status on calls(status);
create index if not exists idx_calls_direction on calls(direction);
create index if not exists idx_calls_created_at on calls(created_at desc);

-- ── transcripts ───────────────────────────────────────────────
create table if not exists transcripts (
    id           uuid primary key default uuid_generate_v4(),
    call_id      uuid references calls(id) on delete cascade,
    role         text not null check (role in ('agent','candidate','system')),
    content      text not null,
    timestamp    timestamptz not null default now(),
    token_count  int
);

create index if not exists idx_transcripts_call on transcripts(call_id, timestamp);

-- ── lead qualifications ───────────────────────────────────────
create table if not exists lead_qualifications (
    id                     uuid primary key default uuid_generate_v4(),
    call_id                uuid references calls(id) on delete cascade unique,
    candidate_id           uuid references candidates(id) on delete cascade,
    is_lead                boolean not null,
    interest_level         text not null
        check (interest_level in ('high','medium','low','not_interested','unclear')),
    sentiment              text check (sentiment in ('positive','neutral','negative')),
    experience_years       numeric,
    current_ctc            text,
    expected_ctc           text,
    notice_period          text,
    current_location       text,
    willing_to_relocate    boolean,
    shift_preference       text,
    languages_spoken       text[],
    key_objections         text[],
    next_action            text
        check (next_action in ('schedule_interview','nurture','send_info','callback','reject','do_not_call')),
    callback_at            timestamptz,
    summary                text,
    confidence             numeric check (confidence between 0 and 1),
    raw_model_output       jsonb,
    created_at             timestamptz not null default now()
);

create index if not exists idx_leads_is_lead on lead_qualifications(is_lead);
create index if not exists idx_leads_interest on lead_qualifications(interest_level);
create index if not exists idx_leads_candidate on lead_qualifications(candidate_id);

-- ── batches (for scheduled campaigns) ─────────────────────────
create table if not exists call_batches (
    id              uuid primary key default uuid_generate_v4(),
    name            text not null,
    voice_provider  text not null default 'smallest',
    scheduled_at    timestamptz,
    total           int not null default 0,
    completed       int not null default 0,
    status          text not null default 'pending'
        check (status in ('pending','running','completed','canceled')),
    created_at      timestamptz not null default now()
);

create table if not exists call_batch_items (
    batch_id      uuid references call_batches(id) on delete cascade,
    candidate_id  uuid references candidates(id) on delete cascade,
    call_id       uuid references calls(id) on delete set null,
    status        text not null default 'pending',
    primary key (batch_id, candidate_id)
);

-- ── updated_at trigger ────────────────────────────────────────
create or replace function set_updated_at() returns trigger as $$
begin
    new.updated_at = now();
    return new;
end;
$$ language plpgsql;

drop trigger if exists trg_candidates_updated on candidates;
create trigger trg_candidates_updated
    before update on candidates
    for each row execute function set_updated_at();

-- ── analytics view ────────────────────────────────────────────
create or replace view v_daily_call_stats as
select
    date_trunc('day', c.created_at) as day,
    c.voice_provider,
    count(*)                                                    as total_calls,
    count(*) filter (where c.status = 'completed')              as completed,
    count(*) filter (where c.status in ('failed','no_answer'))  as failed,
    coalesce(sum(c.duration_seconds),0)                         as total_seconds,
    count(lq.id) filter (where lq.is_lead)                      as leads,
    count(lq.id) filter (where lq.interest_level = 'high')      as hot_leads
from calls c
left join lead_qualifications lq on lq.call_id = c.id
group by 1, 2
order by 1 desc;
