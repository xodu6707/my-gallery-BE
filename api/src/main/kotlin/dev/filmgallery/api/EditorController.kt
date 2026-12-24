package dev.filmgallery.api

import org.springframework.beans.factory.annotation.Value
import org.springframework.http.ResponseEntity
import org.springframework.jdbc.core.JdbcTemplate
import org.springframework.stereotype.Service
import org.springframework.transaction.support.TransactionTemplate
import org.springframework.web.bind.annotation.*
import org.springframework.web.multipart.MultipartFile
import tools.jackson.databind.ObjectMapper
import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration
import java.util.Base64
import java.util.UUID

@RestController
@RequestMapping("/api/editor")
class EditorController(private val jobs: EditorJobs) {
    @PostMapping("/claim")
    fun claim() = jobs.claim()?.let { ResponseEntity.ok(it) } ?: ResponseEntity.noContent().build()

    @GetMapping("/{id}/source")
    fun source(@PathVariable id: UUID, @RequestHeader("X-Edit-Lease") lease: UUID) =
        ResponseEntity.ok().header("Cache-Control", "private, no-store").header("Content-Type", "application/octet-stream")
            .body(jobs.source(id, lease))

    @PostMapping("/{id}/renew")
    fun renew(@PathVariable id: UUID, @RequestHeader("X-Edit-Lease") lease: UUID) = jobs.renew(id, lease)

    @PostMapping("/{id}/fail")
    fun fail(@PathVariable id: UUID, @RequestHeader("X-Edit-Lease") lease: UUID) = jobs.fail(id, lease)

    @PutMapping("/{id}/result", consumes = ["multipart/form-data"])
    fun result(@PathVariable id: UUID, @RequestHeader("X-Edit-Lease") lease: UUID, @RequestPart("file") file: MultipartFile) {
        if (file.size !in 1L..39_999_999L) throw PhotoProblem(413, "INVALID_SIZE", "보정본 크기를 확인하세요.")
        jobs.complete(id, lease, file.bytes)
    }
}

@Service
class EditorJobs(private val jdbc: JdbcTemplate, private val tx: TransactionTemplate,
                 private val storage: StoragePort, private val mapper: ObjectMapper,
                 @Value("\${gallery.ingest.url}") private val endpoint: String,
                 @Value("\${gallery.ingest.token}") private val token: String) {
    private val http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build()
    private val active = """id=? AND edit_lease=? AND edit_state='PROCESSING' AND edit_until>now()
        AND (status='READY' OR (raw_file AND status='PROCESSING')) AND deleted_at IS NULL"""

    fun claim(): Map<String, Any>? = tx.execute {
        jdbc.update("""UPDATE photos SET edit_state='FAILED',edit_lease=NULL,edit_until=NULL,
            status=CASE WHEN status='PROCESSING' THEN 'FAILED' ELSE status END,
            error_code=CASE WHEN status='PROCESSING' THEN 'RAW_FAILED' ELSE error_code END
            WHERE edit_state='PROCESSING' AND edit_until<=now() AND edit_attempts>=3 AND deleted_at IS NULL""")
        val job = jdbc.queryForList("""SELECT id,status FROM photos WHERE deleted_at IS NULL
            AND (status='READY' OR (raw_file AND status IN ('QUEUED','PROCESSING')))
            AND (edit_state='QUEUED' OR (edit_state='PROCESSING' AND edit_until<=now()))
            AND edit_next<=now() AND edit_attempts<3 ORDER BY edit_next,id LIMIT 1 FOR UPDATE SKIP LOCKED""")
            .firstOrNull() ?: return@execute null
        val id = job["id"] as UUID
        val lease = UUID.randomUUID()
        jdbc.update("""UPDATE photos SET edit_state='PROCESSING',edit_attempts=edit_attempts+1,
            status=CASE WHEN status='QUEUED' THEN 'PROCESSING' ELSE status END,
            edit_lease=?,edit_until=now()+interval '5 minutes' WHERE id=?""", lease, id)
        mapOf("id" to id, "lease" to lease, "develop" to (job["status"] != "READY"))
    }

    private fun current(id: UUID, lease: UUID) =
        jdbc.queryForList("SELECT COALESCE(developed_key,original_key) AS original_key,COALESCE(developed_sha256,original_sha256) AS original_sha256,owner_id,status FROM photos WHERE $active", id, lease)
            .firstOrNull() ?: missing()

    fun source(id: UUID, lease: UUID): ByteArray {
        val row = current(id, lease)
        val bytes = storage.get(row["original_key"].toString())
        check(sha256(bytes) == row["original_sha256"])
        current(id, lease)
        return bytes
    }

    fun renew(id: UUID, lease: UUID) {
        if (jdbc.update("UPDATE photos SET edit_until=now()+interval '5 minutes' WHERE $active", id, lease) != 1) missing()
    }

    fun fail(id: UUID, lease: UUID) {
        if (jdbc.update("""UPDATE photos SET edit_state=CASE WHEN edit_attempts>=3 THEN 'FAILED' ELSE 'QUEUED' END,
            status=CASE WHEN status='READY' THEN status WHEN edit_attempts>=3 THEN 'FAILED' ELSE 'QUEUED' END,
            error_code=CASE WHEN status='PROCESSING' AND edit_attempts>=3 THEN 'RAW_FAILED' ELSE error_code END,
            edit_next=now()+interval '15 seconds',edit_lease=NULL,edit_until=NULL WHERE $active""", id, lease) != 1) missing()
    }

    private data class Preview(val view: ByteArray, val thumb: ByteArray, val metadata: String)

    private fun preview(bytes: ByteArray): Preview {
        val request = HttpRequest.newBuilder(URI.create("${endpoint.trimEnd('/')}/process"))
            .timeout(Duration.ofSeconds(120)).header("Authorization", "Bearer $token").header("Content-Type", "image/jpeg")
            .POST(HttpRequest.BodyPublishers.ofByteArray(bytes)).build()
        val response = http.send(request, HttpResponse.BodyHandlers.ofString())
        if (response.statusCode() == 422) throw PhotoProblem(422, "INVALID_JPEG", "보정본을 확인하세요.")
        check(response.statusCode() == 200)
        val result = mapper.readTree(response.body())
        val metadata = result.path("metadata")
        require(metadata.path("exifStatus").asText() == "ABSENT")
        require(listOf("width", "height").all { metadata.path(it).asInt() in 1..7680 })
        return Preview(Base64.getDecoder().decode(result.path("view").asText()),
            Base64.getDecoder().decode(result.path("thumbnail").asText()), metadata.toString())
    }

    fun complete(id: UUID, lease: UUID, bytes: ByteArray) {
        // A lost HTTP response may cause the same lease to send its result twice.
        if (jdbc.queryForList("SELECT id FROM photos WHERE id=? AND edit_lease=? AND (edit_state='READY' OR (developed_key IS NOT NULL AND edit_state IN ('QUEUED','NONE'))) AND deleted_at IS NULL", id, lease).isNotEmpty()) return
        val row = current(id, lease)
        val preview = preview(bytes)
        val developing = row["status"] == "PROCESSING"
        val base = "${row["owner_id"]}/$id/${UUID.randomUUID()}"
        val fullKey = if (developing) "$base/developed.jpg" else "$base/edited.jpg"
        val previewKey = "$base/preview.jpg"
        val thumbKey = "$base/thumb.jpg"
        val keys = listOf(fullKey, previewKey, thumbKey)
        keys.forEach { jdbc.update("INSERT INTO storage_garbage VALUES (?,now()+interval '1 hour')", it) }
        storage.put(fullKey, bytes)
        storage.put(previewKey, preview.view)
        storage.put(thumbKey, preview.thumb)
        tx.executeWithoutResult {
            val updated = if (developing) {
                jdbc.update("""UPDATE photos SET status='READY',developed_key=?,developed_sha256=?,
                    view_key=?,thumb_key=?,metadata=?::jsonb,pipeline_version='arw-srgb-v1',
                    edit_state=CASE WHEN auto_edit THEN 'QUEUED' ELSE 'NONE' END,
                    edit_attempts=0,edit_next=now(),edit_until=NULL WHERE $active""",
                    fullKey, sha256(bytes), previewKey, thumbKey, preview.metadata, id, lease)
            } else {
                jdbc.update("""UPDATE photos SET edit_state='READY',edit_key=?,edit_preview=?,edit_thumb=?,edit_until=NULL
                    WHERE $active""", fullKey, previewKey, thumbKey, id, lease)
            }
            if (updated != 1) missing()
            keys.forEach { jdbc.update("DELETE FROM storage_garbage WHERE object_key=?", it) }
        }
    }
}
