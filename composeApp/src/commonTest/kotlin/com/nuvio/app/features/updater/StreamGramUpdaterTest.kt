package com.nuvio.app.features.updater

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class StreamGramUpdaterTest {
    private val names = listOf(
        "NuvioStreamGram-macOS-arm64-1.0.0.dmg",
        "NuvioStreamGram-macOS-arm64-1.0.0-configured.dmg",
        "NuvioStreamGram-macOS-x86_64-1.0.0.dmg",
        "NuvioStreamGram-macOS-x86_64-1.0.0-configured.dmg",
    )
    private val assets = names.map { AppUpdateAssetCandidate(it, "https://example.com/$it") }
    @Test fun preservesArchitectureAndCredentialVariant() {
        for (configured in listOf(false, true)) {
            for (arch in listOf("arm64", "x86_64")) {
                val result = selectBestUpdateAsset(assets, AppUpdateAssetSelector(
                    fileExtensions = listOf(".dmg"), configuredVariant = configured,
                    requiredNameFragments = listOf(arch),
                ))
                val suffix = if (configured) "-configured" else ""
                assertEquals("NuvioStreamGram-macOS-$arch-1.0.0$suffix.dmg", result?.name)
            }
        }
    }
    @Test fun missingMatchingVariantDoesNotOfferAnotherBuild() {
        assertNull(selectBestUpdateAsset(assets.take(1), AppUpdateAssetSelector(
            fileExtensions = listOf(".dmg"), configuredVariant = true,
            requiredNameFragments = listOf("arm64"),
        )))
        assertNull(selectBestUpdateAsset(assets.take(1), AppUpdateAssetSelector(
            fileExtensions = listOf(".dmg"), configuredVariant = false,
            requiredNameFragments = listOf("x86_64"),
        )))
    }
}
