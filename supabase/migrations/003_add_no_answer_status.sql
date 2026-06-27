ALTER TABLE candidates DROP CONSTRAINT candidates_status_check;
ALTER TABLE candidates ADD CONSTRAINT candidates_status_check CHECK (status IN ('new', 'queued', 'calling', 'called', 'do_not_call', 'invalid', 'error', 'no_answer'));
