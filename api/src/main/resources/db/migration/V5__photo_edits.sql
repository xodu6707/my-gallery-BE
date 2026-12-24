ALTER TABLE photos
    ADD COLUMN edit_state text NOT NULL DEFAULT 'NONE'
        CHECK (edit_state IN ('NONE','QUEUED','PROCESSING','READY','FAILED')),
    ADD COLUMN edit_attempts integer NOT NULL DEFAULT 0,
    ADD COLUMN edit_lease uuid,
    ADD COLUMN edit_until timestamptz,
    ADD COLUMN edit_next timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN edit_key text,
    ADD COLUMN edit_preview text;
CREATE INDEX photos_edit_queue ON photos(edit_next,id)
    WHERE status='READY' AND deleted_at IS NULL AND edit_state IN ('QUEUED','PROCESSING');
