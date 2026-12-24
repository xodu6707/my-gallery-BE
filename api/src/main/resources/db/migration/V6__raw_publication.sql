ALTER TABLE photos
    ADD COLUMN raw_file boolean NOT NULL DEFAULT false,
    ADD COLUMN auto_edit boolean NOT NULL DEFAULT false,
    ADD COLUMN developed_key text,
    ADD COLUMN developed_sha256 char(64),
    ADD COLUMN edit_thumb text,
    ADD COLUMN publish_edited boolean NOT NULL DEFAULT false,
    ADD CONSTRAINT published_edit_exists CHECK (NOT publish_edited OR (published AND edit_preview IS NOT NULL));
UPDATE photos SET auto_edit=true WHERE edit_state <> 'NONE';
CREATE INDEX photos_develop_queue ON photos(edit_next,id)
    WHERE raw_file AND status IN ('QUEUED','PROCESSING') AND deleted_at IS NULL;
