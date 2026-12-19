package com.nuvio.app.features.settings

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.nuvio.app.features.streamgram.EmbeddedStreamGramRegistry
import nuvio.composeapp.generated.resources.*
import org.jetbrains.compose.resources.stringResource

internal fun LazyListScope.streamGramSettingsContent(isTablet: Boolean) {
    item {
        val state by EmbeddedStreamGramRegistry.state.collectAsStateWithLifecycle()
        SettingsSection(title = stringResource(Res.string.streamgram_title), isTablet = isTablet) {
            SettingsGroup(isTablet = isTablet) {
                SettingsSwitchRow(title = stringResource(Res.string.streamgram_enable),
                    description = stringResource(Res.string.streamgram_foreground), checked = state.enabled,
                    isTablet = isTablet, onCheckedChange = EmbeddedStreamGramRegistry::setEnabled)
                SettingsGroupDivider(isTablet = isTablet)
                Column(Modifier.padding(16.dp)) {
                    Text(stringResource(when (state.phase) {
                        "running" -> Res.string.streamgram_running
                        "starting" -> Res.string.streamgram_starting
                        "stopping" -> Res.string.streamgram_stopping
                        "failed" -> Res.string.streamgram_failed
                        else -> Res.string.streamgram_stopped
                    }), modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite }, style = MaterialTheme.typography.titleSmall)
                    if (state.addonStatus == "no-account") Text(stringResource(Res.string.streamgram_no_account))
                    if (state.addonStatus == "selection-required") Text(stringResource(Res.string.streamgram_select_account))
                    if (state.addonStatus == "account-unavailable") Text(stringResource(Res.string.streamgram_account_unavailable))
                    if (state.useAddon && state.addonStatus == "ready" && state.phase == "running") {
                        Text(stringResource(if (state.addonInstalled) Res.string.streamgram_addon_ready else Res.string.streamgram_addon_connecting))
                    }
                    state.error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                    state.addonError?.let { Text(it, color = MaterialTheme.colorScheme.error) }
                }
                SettingsNavigationRow(description = null, title = stringResource(Res.string.streamgram_setup), isTablet = isTablet,
                    enabled = state.phase == "running", onClick = EmbeddedStreamGramRegistry::openSetup)
                SettingsSwitchRow(title = stringResource(Res.string.streamgram_addon),
                    description = stringResource(Res.string.streamgram_addon_description), checked = state.useAddon,
                    isTablet = isTablet, onCheckedChange = EmbeddedStreamGramRegistry::setAddonEnabled)
                SettingsSwitchRow(title = stringResource(Res.string.streamgram_lan),
                    description = stringResource(Res.string.streamgram_lan_description), checked = state.lanEnabled,
                    isTablet = isTablet, onCheckedChange = EmbeddedStreamGramRegistry::setLanEnabled)
                if (state.accounts.isNotEmpty() && (state.accounts.size > 1 || state.addonStatus == "account-unavailable")) {
                    SettingsGroupDivider(isTablet = isTablet)
                    Text(stringResource(Res.string.streamgram_accounts), Modifier.padding(16.dp), style = MaterialTheme.typography.titleSmall)
                    state.accounts.forEach { account ->
                        SettingsNavigationRow(description = null, title = if (account.id == state.selectedAccount)
                            stringResource(Res.string.streamgram_account_selected, account.label) else account.label,
                            isTablet = isTablet, onClick = { EmbeddedStreamGramRegistry.selectAccount(account.id) })
                    }
                }
                if (state.enabled) {
                    SettingsNavigationRow(description = null, title = stringResource(Res.string.streamgram_retry), isTablet = isTablet,
                        onClick = EmbeddedStreamGramRegistry::retry)
                }
            }
            Text(stringResource(Res.string.streamgram_setup_help), Modifier.padding(16.dp), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(Res.string.streamgram_version, state.version), Modifier.padding(horizontal = 16.dp),
                style = MaterialTheme.typography.bodySmall)
            SettingsNavigationRow(description = null, title = stringResource(Res.string.streamgram_notices), isTablet = isTablet,
                onClick = EmbeddedStreamGramRegistry::openNotices)
        }
        if (state.diagnostics.isNotBlank()) {
            SettingsSection(title = stringResource(Res.string.streamgram_diagnostics), isTablet = isTablet) {
                SelectionContainer { Text(state.diagnostics, Modifier.padding(16.dp), style = MaterialTheme.typography.bodySmall) }
            }
        }
    }
}
