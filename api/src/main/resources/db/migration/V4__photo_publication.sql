ALTER TABLE photos ADD COLUMN published boolean NOT NULL DEFAULT false;
CREATE INDEX photos_public_order ON photos(session_id, sort_order, id)
    WHERE published AND status = 'READY' AND deleted_at IS NULL;
