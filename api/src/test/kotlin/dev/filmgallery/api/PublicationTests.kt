package dev.filmgallery.api

import org.junit.jupiter.api.Test
import org.mockito.Mockito
import org.springframework.jdbc.core.JdbcTemplate
import tools.jackson.databind.ObjectMapper
import java.util.UUID
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class PublicationTests {
    @Test
    fun revocationDuringStorageReadWithholdsBytes() {
        val id = UUID.randomUUID()
        val jdbc = Mockito.mock(JdbcTemplate::class.java)
        val storage = Mockito.mock(StoragePort::class.java)
        val service = PhotoService(jdbc, storage, ObjectMapper(), 1024)
        val visible = mutableListOf(mutableMapOf<String, Any?>("view_key" to "preview.jpg"))
        Mockito.`when`(jdbc.queryForList(Mockito.anyString(), Mockito.eq(id))).thenReturn(visible)
        Mockito.`when`(storage.get("preview.jpg")).thenAnswer {
            visible.clear()
            byteArrayOf(1)
        }
        assertEquals(404, assertFailsWith<PhotoProblem> { service.publicImage(id, "view") }.status)
        Mockito.verify(storage).get("preview.jpg")
    }
}
