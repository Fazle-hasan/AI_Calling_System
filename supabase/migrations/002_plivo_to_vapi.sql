-- ─────────────────────────────────────────────────────────────
-- Plivo → Vapi migration
-- Renames the provider-call-id column on the calls table.
-- Idempotent: safe to run on a fresh DB (001 already names the column
-- vapi_call_id) or on an existing DB that still has plivo_call_uuid.
-- ─────────────────────────────────────────────────────────────

do $$
begin
    if exists (
        select 1 from information_schema.columns
        where table_name = 'calls' and column_name = 'plivo_call_uuid'
    ) then
        alter table calls rename column plivo_call_uuid to vapi_call_id;
    end if;
end$$;

-- Make sure the unique constraint name follows the new column.
do $$
begin
    if exists (
        select 1 from pg_constraint
        where conname = 'calls_plivo_call_uuid_key'
    ) then
        alter table calls rename constraint calls_plivo_call_uuid_key to calls_vapi_call_id_key;
    end if;
end$$;
