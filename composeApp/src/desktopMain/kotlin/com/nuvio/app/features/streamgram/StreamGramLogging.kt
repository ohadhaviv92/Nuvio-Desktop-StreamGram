package com.nuvio.app.features.streamgram

import co.touchlab.kermit.LogWriter
import co.touchlab.kermit.Logger
import co.touchlab.kermit.Severity

internal fun configureStreamGramLogging() {
    Logger.setLogWriters(object : LogWriter() {
        override fun log(severity: Severity, message: String, tag: String, throwable: Throwable?) {
            println("$severity/$tag: ${redactStreamGramUrls(message)}")
            throwable?.let { println(redactStreamGramUrls(it.stackTraceToString())) }
        }
    })
}
