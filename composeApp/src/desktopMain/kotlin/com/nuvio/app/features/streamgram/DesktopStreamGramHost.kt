package com.nuvio.app.features.streamgram

import com.nuvio.app.core.storage.DesktopStorage
import java.awt.Desktop
import java.io.File
import java.net.URI
import java.nio.file.Files
import java.nio.file.attribute.PosixFilePermissions
import java.util.UUID
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.*
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
private data class DesktopServerState(
    val nonce: String = "", val pid: Long = 0, val phase: String = "stopped",
    val version: String = "", val node: String = "", val rssMiB: Int = 0,
    val startupSeconds: Double = 0.0, val updatedAt: Long = 0,
    val error: String? = null, val addonStatus: String = "no-account",
    val telegramStartup: String = "pending",
    val manifestUrl: String? = null, val accounts: List<StreamGramAccount> = emptyList(),
)

/** All process transitions are serialized. Never adopts an existing server on port 8770. */
internal object DesktopStreamGramHost : EmbeddedStreamGramNativeBridge {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex()
    private val json = Json { ignoreUnknownKeys = true }
    private val store by lazy { DesktopStorage.store("streamgram") }
    private val home by lazy { DesktopStorage.rootDir.resolve("StreamGram").toFile() }
    private var process: Process? = null
    private var nonce = ""
    private var monitor: Job? = null
    private var fileLock: java.nio.channels.FileLock? = null
    private var lockChannel: java.nio.channels.FileChannel? = null
    private var enabled = false
    private var useAddon = true
    private var lan = false
    private var selected = ""
    private var last = DesktopServerState()

    /** Runs `--streamgram-smoke <dir>` headlessly and returns true when handled. */
    fun handleSmokeArgs(args: Array<String>): Boolean {
        if (args.size != 2 || args[0] != "--streamgram-smoke") return false
        System.setProperty("nuvio.streamgram.smokeDataDir", java.nio.file.Paths.get(args[1]).toAbsolutePath().toString())
        initialize()
        try {
            setEnabled(true)
            runBlocking {
                withTimeout(65_000) {
                    val state = EmbeddedStreamGramRegistry.state
                    while (state.value.phase !in listOf("running", "failed")) delay(100)
                    check(state.value.phase == "running") { state.value.error ?: "StreamGram startup failed" }
                }
            }
            println("Packaged desktop host started StreamGram successfully.")
        } finally {
            shutdown()
        }
        return true
    }

    fun initialize(launchedAt: kotlin.time.TimeMark = kotlin.time.TimeSource.Monotonic.markNow()) {
        EmbeddedStreamGramRegistry.register(this)
        enabled = store.getBoolean("enabled") ?: false
        useAddon = store.getBoolean("useAddon") ?: true
        lan = store.getBoolean("lan") ?: false
        selected = store.getString("account") ?: ""
        publish(last)
        Runtime.getRuntime().addShutdownHook(Thread({ shutdown() }, "streamgram-shutdown"))
        if (enabled && useAddon) {
            StreamGramStartup.begin(scope, EmbeddedStreamGramRegistry.state, launchedAt)
        }
        if (enabled) scope.launch { lock.withLock { start(checkTelegram = useAddon) } }
    }

    override fun setEnabled(enabled: Boolean) { scope.launch { lock.withLock {
        this@DesktopStreamGramHost.enabled = enabled
        store.putBoolean("enabled", enabled)
        if (enabled) start() else stop()
    } } }

    override fun setAddonEnabled(enabled: Boolean) { scope.launch { lock.withLock {
        useAddon = enabled
        store.putBoolean("useAddon", enabled)
        publish(last)
    } } }

    override fun setLanEnabled(enabled: Boolean) { scope.launch { lock.withLock {
        lan = enabled
        store.putBoolean("lan", enabled)
        stop()
        if (this@DesktopStreamGramHost.enabled) start()
    } } }

    override fun selectAccount(id: String) { scope.launch { lock.withLock {
        if (last.accounts.none { it.id == id }) return@withLock
        selected = id
        store.putString("account", id)
        stop()
        if (enabled) start()
    } } }

    override fun retry() { scope.launch { lock.withLock {
        stop()
        if (enabled) start()
    } } }

    override fun openSetup() { scope.launch { lock.withLock {
        // Opening setup requires a fresh handshake from our live child.
        val child = process
        if (child?.isAlive != true || readState(child)?.phase != "running") return@withLock
        runCatching { Desktop.getDesktop().browse(URI("http://127.0.0.1:8770/")) }
            .onFailure { publish(last.copy(error = "Could not open the browser. Open http://127.0.0.1:8770/ manually.")) }
    } } }

    override fun openNotices() { scope.launch {
        runCatching { Desktop.getDesktop().open(DesktopStreamGramResources.directory().resolve("DESKTOP-NOTICES.md")) }
            .onFailure { lock.withLock { publish(last.copy(error = "Could not open bundled notices. See STREAMGRAM-DESKTOP.md in the source repository.")) } }
    } }

    private fun start(checkTelegram: Boolean = false) {
        if (process?.isAlive == true) return
        try {
            home.mkdirs()
            runCatching { Files.setPosixFilePermissions(home.toPath(), PosixFilePermissions.fromString("rwx------")) }
            // Prevent a second app instance from overwriting this instance's private handoff.
            lockChannel = java.nio.channels.FileChannel.open(home.resolve("host.lock").toPath(),
                java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.WRITE)
            fileLock = lockChannel!!.tryLock() ?: error("StreamGram already has a host")
            File(home, "state.json").delete()
            File(home, "addon.json").delete()
            val resources = DesktopStreamGramResources.directory()
            val windows = System.getProperty("os.name").contains("win", ignoreCase = true)
            val node = resources.resolve(if (windows) "node.exe" else "node")
            check(node.isFile && resources.resolve("server/dist/bootstrap.js").isFile)
            nonce = UUID.randomUUID().toString()
            publish(DesktopServerState(phase = "starting"))
            val builder = ProcessBuilder(node.absolutePath, resources.resolve("desktop-bootstrap.cjs").absolutePath)
                .directory(resources)
                .redirectOutput(ProcessBuilder.Redirect.DISCARD)
                .redirectError(ProcessBuilder.Redirect.DISCARD)
            builder.environment().apply {
                // Do not let external Node injection/config override the bundled runtime.
                remove("NODE_OPTIONS"); remove("NODE_PATH")
                put("NUVIO_SG_CHECK_TELEGRAM", if (checkTelegram) "1" else "0")
                put("NUVIO_SG_DATA", home.absolutePath)
                put("NUVIO_SG_NONCE", nonce)
                put("NUVIO_SG_LAN", if (lan) "1" else "0")
                put("NUVIO_SG_PORT", "8770")
                put("STREAMGRAM_ADDON_ACCOUNT_TOKEN", selected)
            }
            val child = builder.start()
            process = child
            monitor = scope.launch {
                val deadline = System.currentTimeMillis() + 60_000
                while (isActive) {
                    delay(500)
                    lock.withLock {
                        if (process !== child) return@launch
                        val state = readState(child)
                        if (state != null) publish(state)
                        if (!child.isAlive) {
                            if (last.phase != "failed") publish(last.copy(phase = "failed", manifestUrl = null, error = "StreamGram stopped unexpectedly. Restart it to reconnect."))
                            releaseProcess()
                            return@launch
                        }
                        if ((last.phase == "starting" && System.currentTimeMillis() > deadline) ||
                            (last.phase == "running" && (state == null || System.currentTimeMillis() - state.updatedAt > 15_000))) {
                            stop()
                            publish(last.copy(phase = "failed", error = "StreamGram is not responding. Restart it to reconnect."))
                            return@launch
                        }
                    }
                }
            }
        } catch (error: Throwable) {
            releaseProcess()
            val message = when {
                error is java.nio.channels.OverlappingFileLockException -> "StreamGram is already running in another app instance. Close it and retry."
                error is java.io.IOException && error.message?.contains("error=13") == true -> "The bundled server cannot execute. Reinstall a current Nuvio StreamGram build to restore its permissions."
                else -> "StreamGram could not start. Check the bundled resources, storage permissions, or another running app instance."
            }
            publish(DesktopServerState(phase = "failed", error = message))
        }
    }

    private fun readState(child: Process): DesktopServerState? = runCatching {
        json.decodeFromString<DesktopServerState>(File(home, "state.json").readText())
            .takeIf { it.nonce == nonce && it.pid == child.pid() }
    }.getOrNull()

    private fun publish(state: DesktopServerState) {
        last = state
        val manifest = state.manifestUrl?.takeIf(::isEmbeddedStreamGramUrl)
        EmbeddedStreamGramRegistry.publish(enabled, useAddon, lan, state.phase, state.version.ifBlank { "1.2.0" },
            "StreamGram ${state.version.ifBlank { "1.2.0" }} · Node ${state.node}\nStartup: ${state.startupSeconds}s · Server memory: ${state.rssMiB} MiB",
            state.error, state.addonStatus, json.encodeToString(kotlinx.serialization.builtins.ListSerializer(StreamGramAccount.serializer()), state.accounts), selected,
            manifest.takeIf { process?.isAlive == true }, state.telegramStartup)
    }

    private fun stop() {
        monitor?.cancel(); monitor = null
        publish(last.copy(phase = "stopping", manifestUrl = null))
        process?.let { child ->
            runCatching { child.outputStream.write("{\"action\":\"stop\"}\n".toByteArray()); child.outputStream.flush() }
            if (!child.waitFor(6, TimeUnit.SECONDS)) {
                child.destroy()
                if (!child.waitFor(1, TimeUnit.SECONDS)) child.destroyForcibly().waitFor(2, TimeUnit.SECONDS)
            }
        }
        releaseProcess()
        publish(DesktopServerState())
    }

    private fun releaseProcess() {
        process = null
        fileLock?.release(); fileLock = null
        lockChannel?.close(); lockChannel = null
    }

    fun shutdown() = runBlocking { lock.withLock { stop() } }
}

internal object DesktopStreamGramResources {
    fun directory(): File {
        System.getProperty("compose.application.resources.dir")?.let { return File(it, "streamgram") }
        val system = System.getProperty("os.name").lowercase().let { if (it.contains("mac")) "darwin" else if (it.contains("win")) "win" else "linux" }
        val arch = if (System.getProperty("os.arch") in listOf("arm64", "aarch64")) "arm64" else "x64"
        return listOf(File("build/streamgram-desktop/$system-$arch/streamgram"), File("../build/streamgram-desktop/$system-$arch/streamgram"))
            .firstOrNull { it.isDirectory } ?: error("Prepare bundled StreamGram resources first")
    }
    val configured: Boolean by lazy {
        runCatching { Json.parseToJsonElement(directory().resolve("build.json").readText()).toString().contains("\"configured\":true") }.getOrDefault(false)
    }
}
