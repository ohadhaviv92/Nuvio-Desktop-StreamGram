package com.nuvio.app.features.streamgram

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue
import kotlin.time.Duration.Companion.seconds
import kotlin.time.TestTimeSource
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest

@OptIn(ExperimentalCoroutinesApi::class)
class StreamGramStartupTest {
    private val running = EmbeddedStreamGramState(enabled = true, phase = "running", addonStatus = "ready")

    @Test
    fun waitsForAccountAndAddonOnce() = runTest {
        val state = MutableStateFlow(running.copy(phase = "stopped"))
        StreamGramStartup.begin(this, state, TestTimeSource().markNow())
        runCurrent()
        assertTrue(StreamGramStartup.pending.value)
        state.value = running.copy(addonInstalled = true)
        advanceTimeBy(2000)
        assertTrue(StreamGramStartup.pending.value)
        state.value = running.copy(telegramStartup = "connected")
        runCurrent()
        assertTrue(StreamGramStartup.pending.value)
        state.value = state.value.copy(addonInstalled = true)
        runCurrent()
        assertFalse(StreamGramStartup.pending.value)
        state.value = running
        runCurrent()
        assertFalse(StreamGramStartup.pending.value)
    }

    @Test
    fun failuresAndSkippedChecksReleaseImmediately() = runTest {
        for (state in listOf(
            running.copy(enabled = false), running.copy(useAddon = false),
            running.copy(telegramStartup = "skipped"), running.copy(phase = "failed"),
            running.copy(telegramStartup = "failed"), running.copy(addonError = "Unavailable"),
        )) {
            StreamGramStartup.awaitStartup(MutableStateFlow(state), TestTimeSource().markNow())
            assertEquals(0L, testScheduler.currentTime)
        }
    }

    @Test
    fun deadlineIncludesEarlierStartupWork() = runTest {
        val clock = TestTimeSource()
        val launch = clock.markNow()
        clock += 3.seconds
        StreamGramStartup.awaitStartup(MutableStateFlow(running), launch)
        assertEquals(7000L, testScheduler.currentTime)
        clock += 8.seconds
        StreamGramStartup.awaitStartup(MutableStateFlow(running), launch)
        assertEquals(7000L, testScheduler.currentTime)
    }
}
