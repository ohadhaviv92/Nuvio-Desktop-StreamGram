package com.nuvio.app.features.streamgram

import kotlin.time.TimeMark
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

// Started only by the desktop host at process launch. Server restarts never re-arm the logo.
internal object StreamGramStartup {
    private val waiting = MutableStateFlow(false)
    val pending = waiting.asStateFlow()

    fun begin(scope: CoroutineScope, state: StateFlow<EmbeddedStreamGramState>, launchedAt: TimeMark) {
        waiting.value = true
        scope.launch {
            try {
                awaitStartup(state, launchedAt)
            } finally {
                waiting.value = false
            }
        }
    }

    internal suspend fun awaitStartup(state: StateFlow<EmbeddedStreamGramState>, launchedAt: TimeMark) {
        withTimeoutOrNull(10_000L - launchedAt.elapsedNow().inWholeMilliseconds) {
            state.first {
                !it.enabled || !it.useAddon || it.phase in listOf("failed", "stopping") ||
                    it.telegramStartup in listOf("failed", "skipped") || it.addonError != null ||
                    (it.phase == "running" && it.telegramStartup == "connected" && it.addonInstalled)
            }
        }
    }
}
