package com.nuvio.app.features.streamgram

import com.nuvio.app.features.addons.AddonRepository
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

interface EmbeddedStreamGramNativeBridge {
    fun setEnabled(enabled: Boolean)
    fun setAddonEnabled(enabled: Boolean)
    fun setLanEnabled(enabled: Boolean)
    fun selectAccount(id: String)
    fun openSetup()
    fun openNotices()
    fun retry()
}

@Serializable
data class StreamGramAccount(val id: String, val label: String)

data class EmbeddedStreamGramState(
    val supported: Boolean = false,
    val enabled: Boolean = false,
    val useAddon: Boolean = true,
    val lanEnabled: Boolean = false,
    val phase: String = "stopped",
    val version: String = "",
    val diagnostics: String = "",
    val error: String? = null,
    val addonError: String? = null,
    val addonInstalled: Boolean = false,
    val telegramStartup: String = "pending",
    val addonStatus: String = "no-account",
    val accounts: List<StreamGramAccount> = emptyList(),
    val selectedAccount: String = "",
)

/** Native status contains no account URLs in diagnostics; the handoff stays private. */
object EmbeddedStreamGramRegistry {
    private var bridge: EmbeddedStreamGramNativeBridge? = null
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(EmbeddedStreamGramState())
    val state = _state.asStateFlow()
    private val requestedManifest = MutableStateFlow<String?>(null)
    private val retryGeneration = MutableStateFlow(0L)
    private val json = Json { ignoreUnknownKeys = true }

    init {
        scope.launch {
            combine(requestedManifest, AddonRepository.uiState, retryGeneration) { url, addons, generation ->
                Triple(url, url != null && addons.addons.any { it.manifestUrl == url }, generation)
            }.distinctUntilChanged().collectLatest { (url, present, _) ->
                _state.update { it.copy(addonInstalled = present) }
                if (url != null && present) return@collectLatest
                try {
                    AddonRepository.syncEmbeddedStreamGramAddon(url)
                    _state.update { it.copy(addonError = null) }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Throwable) {
                    _state.update { it.copy(addonError = "Could not load the local addon. Check that StreamGram is running, then retry.") }
                }
            }
        }
    }

    fun register(nativeBridge: EmbeddedStreamGramNativeBridge) {
        AddonRepository.enableEmbeddedStreamGramSupport()
        bridge = nativeBridge
        _state.update { it.copy(supported = true) }
    }

    fun publish(enabled: Boolean, useAddon: Boolean, lanEnabled: Boolean, phase: String,
                version: String, diagnostics: String, error: String?, addonStatus: String,
                accountsJson: String, selectedAccount: String, manifestUrl: String?, telegramStartup: String = "skipped") {
        val accounts = runCatching { json.decodeFromString<List<StreamGramAccount>>(accountsJson) }.getOrDefault(emptyList())
        _state.update { it.copy(supported = true, enabled = enabled, useAddon = useAddon,
            lanEnabled = lanEnabled, phase = phase, version = version, diagnostics = diagnostics,
            error = error, telegramStartup = telegramStartup, addonStatus = addonStatus, accounts = accounts, selectedAccount = selectedAccount) }
        requestedManifest.value = manifestUrl.takeIf { enabled && useAddon && phase == "running" }
    }

    fun setEnabled(enabled: Boolean) {
        if (!enabled) requestedManifest.value = null
        _state.update { it.copy(enabled = enabled, phase = if (enabled) "starting" else "stopping") }
        bridge?.setEnabled(enabled)
    }
    fun setAddonEnabled(enabled: Boolean) {
        if (!enabled) requestedManifest.value = null
        _state.update { it.copy(useAddon = enabled) }
        bridge?.setAddonEnabled(enabled)
    }
    fun setLanEnabled(enabled: Boolean) {
        _state.update { it.copy(lanEnabled = enabled) }
        bridge?.setLanEnabled(enabled)
    }
    fun selectAccount(id: String) {
        if (_state.value.accounts.none { it.id == id }) return
        _state.update { it.copy(selectedAccount = id) }
        bridge?.selectAccount(id)
    }
    fun openSetup() { bridge?.openSetup() }
    fun openNotices() { bridge?.openNotices() }
    fun retry() {
        retryGeneration.update { it + 1 }
        bridge?.retry()
    }
}

internal fun isEmbeddedStreamGramUrl(url: String): Boolean =
    url.startsWith("http://127.0.0.1:8770/") &&
        url.removePrefix("http://127.0.0.1:8770/").matches(Regex("[A-Za-z0-9_-]+/manifest\\.json"))

/** Used at the desktop logging boundary, including exception stack traces. */
internal fun redactStreamGramUrls(text: String): String =
    Regex("http://(?:127\\.0\\.0\\.1|localhost):8770/[^\\s\"<>]*").replace(text, "http://127.0.0.1:8770/[private]")
