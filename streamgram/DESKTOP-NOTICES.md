# Bundled StreamGram desktop components

Nuvio Desktop is GPL-3.0: https://github.com/NuvioMedia/NuvioDesktop.
This fork preserves its LICENSE and source history.

StreamGram 1.2.0 (MIT), source revision
2f0a7cfa90fdd995e0412e517045ab0f45e0321f:
https://github.com/ohadhaviv92/streamgram/tree/2f0a7cfa90fdd995e0412e517045ab0f45e0321f
The bundled server/LICENSE contains its license.

Node.js 24.24.0 (MIT and third-party notices): https://nodejs.org/
The bundled NODE_LICENSE contains the full distribution license/notices.

The portable server uses its unchanged, portable dependencies, including
teleproto and cifrante's established portable fallback. No iOS crypto adapter is
used. Individual dependency notices remain in server/node_modules; the generated
dependencies.json records package versions, paths and declared licenses.
Supplemental MIT texts for consola and tr46 are in licenses/.

All runtime inputs are pinned by SHA-256 in desktop-versions.json. The generated
integrity.json inventories the files included in this build. Updates are shipped
through new app packages; there is no runtime dependency installer.
