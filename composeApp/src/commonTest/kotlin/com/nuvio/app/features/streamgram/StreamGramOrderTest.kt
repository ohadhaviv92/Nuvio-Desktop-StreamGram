package com.nuvio.app.features.streamgram

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

class StreamGramOrderTest {
    @Test
    fun restoresAddonPositionAfterStartup() {
        val addons = listOf("a", "b")
        assertEquals(listOf("local", "a", "b"), addons.withEmbeddedAddon("local", 0))
        assertEquals(listOf("a", "local", "b"), addons.withEmbeddedAddon("local", 1))
        assertEquals(addons + "local", addons.withEmbeddedAddon("local", null))
        assertEquals(addons + "local", addons.withEmbeddedAddon("local", 9))
    }

    @Test
    fun restoresLiveAndFoldersIndependentlyDuringRemoteRefresh() {
        val id = catalogOwnerId("http://127.0.0.1:8770/private/manifest.json", "regular")
        val live = "$id:tv:telegram_live"
        val folders = "$id:series:telegram_folders"
        assertFalse("private" in id)
        assertEquals(id, localOrderKey("http://127.0.0.1:8770/changed/manifest.json"))
        assertEquals("regular", catalogOwnerId("https://example.org/manifest.json", "regular"))
        assertEquals(
            listOf(live, "b", "a", folders, "c"),
            restoreEmbeddedCatalogOrder(listOf("b", "a", "c"), mapOf(folders to 3, live to 0)),
        )
    }
}
