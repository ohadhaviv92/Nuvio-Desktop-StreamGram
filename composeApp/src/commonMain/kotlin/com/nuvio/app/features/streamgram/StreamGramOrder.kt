package com.nuvio.app.features.streamgram

// Separate the embedded catalogs from a regular StreamGram installation, even before startup.
internal const val EMBEDDED_STREAMGRAM_ID = "local.streamgram.embedded"

internal fun <T> List<T>.withEmbeddedAddon(addon: T, position: Int?): List<T> =
    toMutableList().apply { add(position?.coerceIn(0, size) ?: size, addon) }

internal fun catalogOwnerId(manifestUrl: String, manifestId: String): String =
    if (isEmbeddedStreamGramUrl(manifestUrl)) EMBEDDED_STREAMGRAM_ID else manifestId

internal fun isEmbeddedCatalogKey(key: String): Boolean = key.startsWith("$EMBEDDED_STREAMGRAM_ID:")

// A remote list omits local rows. Reserve their slots even when their manifest is still loading.
internal fun restoreEmbeddedCatalogOrder(remote: List<String>, positions: Map<String, Int>): List<String> {
    val result = remote.filterNot(::isEmbeddedCatalogKey).toMutableList()
    positions.entries.sortedBy { it.value }.forEach { (key, index) ->
        result.add(index.coerceIn(0, result.size), key)
    }
    return result
}

// Built-in Usenet stores the list of sources above it. Never put the account URL there.
internal fun localOrderKey(url: String): String =
    if (isEmbeddedStreamGramUrl(url)) EMBEDDED_STREAMGRAM_ID else url
