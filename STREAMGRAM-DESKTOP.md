# Nuvio StreamGram Desktop

A public GPL-3.0 fork of [Nuvio Desktop](https://github.com/NuvioMedia/NuvioDesktop),
based on its `Dev` branch. The app bundles StreamGram 1.2.0 and Node.js 24.24.0.
No separate Node, npm, Docker, or StreamGram installation is needed by app users.

Repository: https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram

## Use

1. Open **Settings → Integrations → StreamGram** and enable StreamGram.
2. Click **Open setup** to open `http://127.0.0.1:8770/` in your browser.
3. Enter Telegram API ID/hash and a TMDB bearer token if the app was built without
   credentials. Complete Telegram login on the StreamGram setup page.
4. Keep the server Public URL at `http://127.0.0.1:8770` for playback on this computer.
5. The selected account's addon appears automatically. With multiple Telegram
   accounts, select one in Nuvio's StreamGram settings.

The server runs while the desktop app is running. Closing the app stops the
server; disabling it preserves configuration and sessions. **Restart StreamGram**
recovers after a failure. A port conflict is reported; Nuvio does not adopt the
other server. LAN access is optional and off by default. When enabled, setup is
available on this computer's local network address, port 8770.

The server is a child process with a private status handoff tied to its launch
nonce and PID. Closing the parent stdin pipe also stops it on Windows. Startup,
health monitoring, account changes, shutdown and restart are managed by the app.
A storage lock prevents two app instances from sharing the same server state.

## App identity and storage

- Display/window name: **Nuvio StreamGram**; package/launcher: `NuvioStreamGram`.
- macOS bundle and Flatpak ID: `com.shontimedia.nuvio.streamgram.desktop`.
- Windows MSI upgrade UUID is distinct from official Nuvio and remains stable.
- macOS settings: `~/Library/Application Support/NuvioStreamGram`.
- Windows settings: `%APPDATA%/NuvioStreamGram`.
- Linux settings: `$XDG_CONFIG_HOME/nuvio-streamgram` (default `~/.config/nuvio-streamgram`).
  Flatpak uses its own sandbox config directory.
- StreamGram sessions/configuration: `StreamGram/data` under the settings directory.

Updates preserve these directories. Local account manifest URLs are runtime
entries, excluded from addon persistence and cloud sync. Desktop logging redacts
StreamGram loopback URL paths, including exception traces. Raw child output is
not copied into app logs. The private status file contains account IDs/manifest
URLs and must remain private along with session data.

Update discovery points to this fork and preserves architecture, Linux package
format, and credential variant. AppImage updates use Nuvio’s in-app updater;
external AppImageUpdate discovery metadata is omitted to avoid mixing credential
variants. Flatpak follows upstream's manual/store-managed
update behavior. Configured and unconfigured packages share one installation
identity: users can switch variants deliberately by installing the other package.

## Local builds

Requirements follow upstream: Java 25, Python 3.12+, Git LFS, the platform's native
player/build tools and any Android SDK needed during Gradle configuration.
Fetch only your platform's LFS runtime. See the upstream README below for native
player prerequisites. No iOS frameworks or mobile submodules are needed for desktop.

Prepare an ignored `local.properties` with `NUVIO_SUPABASE_URL` and
`NUVIO_SUPABASE_ANON_KEY` from your Nuvio backend's public client configuration.
Use an anon JWT or publishable key. Optional Trakt/MDBList/TMDB app integration
keys are independent of StreamGram credentials. Signing and telemetry are optional.

```sh
# Defaults to this host's platform; all downloads are SHA-256 verified.
python3 scripts/prepare-streamgram-desktop.py
python3 scripts/test-streamgram-build-config.py
python3 scripts/test-streamgram-release-policy.py
python3 scripts/test-streamgram-desktop.py
./gradlew :composeApp:desktopTest --tests '*EmbeddedStreamGramPolicyTest' --tests '*StreamGramUpdaterTest' --no-configuration-cache

# Run from source after preparation:
./gradlew :composeApp:run

# Use the appropriate platform task:
./gradlew :composeApp:packageReleaseDmg -Pcompose.desktop.packaging.checkJdkVendor=false --no-configuration-cache
# Windows: gradlew.bat :composeApp:packageReleaseMsi -Pnuvio.webview2.dir=<SDK>
# Linux: :composeApp:packageReleaseDeb / packageReleaseRpm / packageReleaseAppImage
```

Windows CI stages installers in `D:/nuvio-sg-dist` to keep WiX input paths below
its path-length limit. Local Windows builds in a long checkout can use
`-- -Pnuvio.desktop.distDir=C:/nuvio-sg-dist` with the build helper. Published MSIs
still appear under `composeApp/build/compose/release-msis`.

The preparation target can be explicitly selected with `--target darwin-arm64`,
`darwin-x64`, `win-x64`, or `linux-x64`. Each build runner must match its target.
Resources are staged under `build/streamgram-desktop/<target>/streamgram` and
copied into the native distribution's application resources, outside the JAR.
The server retains its established portable dependency implementations, including
cifrante's fallback; the iOS-specific crypto bridge is not used on desktop.

The convenient build command mirrors the iOS project's credential switches:

```sh
# Edit the ignored streamgram.env.local with your Telegram and TMDB values.
python3 scripts/build-streamgram-desktop.py --with-credentials
# Build without bundled values; users enter them on the StreamGram setup page:
python3 scripts/build-streamgram-desktop.py --without-credentials
# Optional file/format and extra Gradle arguments:
python3 scripts/build-streamgram-desktop.py --with-credentials --env-file /private/streamgram.env --format dmg -- --console=plain
```

The helper sets the same credential variant for preparation and Gradle packaging.
It defaults to DMG on macOS, MSI on Windows, and DEB on Linux. Other Linux formats
use `--format rpm` or `--format appimage`; supply appimagetool for AppImage builds.
Local compilation uses the current host OS. Use the GitHub workflow to build all
operating systems together with the same credential option.

To build with embedded credentials, copy `streamgram.env.example` to the ignored
`streamgram.env.local`, enter your values, and set `STREAMGRAM_BUNDLE_CREDENTIALS=1`
for **both preparation and Gradle packaging**. Configured asset names end in
`-configured`. Without opt-in, the preparer does not read that file and clears
inherited credentials before starting the bundled server. Reprepare resources
when changing variants. Credentials in configured packages are extractable.

The full Node license, server license, package notices, generated dependency
inventory and resource checksums are bundled. See
[desktop notices](streamgram/DESKTOP-NOTICES.md). The input pins are in
`streamgram/desktop-versions.json`; changing them requires fresh runtime/package
validation. The app never downloads dependency updates at runtime.

## GitHub Actions and releases

Open [Build Nuvio StreamGram Desktop](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/workflows/desktop-release.yml)
and click **Run workflow** on the default `Dev` branch.

- **artifact** (default): build selected platforms and upload downloadable Actions
  artifacts. Does not create a release or a tag.
- **draft**: build all platforms and create a draft GitHub release.
- **publish**: build all platforms and publish a GitHub release.
- **Bundle credentials**: include Telegram/TMDB values from the three
  repository secrets; missing or invalid inputs fail before packaging.
- **Show masked bundled credential fields**: show masked fields in setup.

Supported outputs: macOS arm64/Intel DMG, Windows x64 MSI, Linux x86_64 DEB/RPM/
AppImage/Flatpak, and AppImage zsync metadata. Packages are unsigned and macOS
packages are not notarized. Build-only artifacts expire after 14 days.

Required repository secret:

- `NUVIO_DESKTOP_LOCAL_PROPERTIES_BASE64`: base64 of the public backend client
  properties above, plus any optional app integration keys.

Required secrets for automatic releases and manually configured builds:

- `STREAMGRAM_TELEGRAM_API_ID`
- `STREAMGRAM_TELEGRAM_API_HASH`
- `STREAMGRAM_TMDB_BEARER_TOKEN`

Telemetry is off without a DSN. Optional fork telemetry may supply
`SENTRY_DESKTOP_DSN`; packaging does not require `SENTRY_AUTH_TOKEN` or upload to
upstream's Sentry project. Mobile release/store-feed workflows are removed.

To release a new version, update `VERSION_NAME` and increment `VERSION_CODE` in
`composeApp/Configuration/DesktopVersion.properties`, commit and push application
changes, then run **draft/publish** on `Dev`. Alternatively push a matching tag:

```sh
git tag -a streamgram-desktop-v<VERSION_NAME> -m 'Nuvio StreamGram Desktop <VERSION_NAME>'
git push origin streamgram-desktop-v<VERSION_NAME>
```

Tag pushes and scheduled releases publish configured packages for all platforms. Hyphenated versions
are prereleases. Manual configured builds can add configured assets to the same
version only from the exact same source commit. Reruns replace matching assets
only when the existing tag's commit and release visibility match. They never
move tags or silently publish a draft. A failed platform blocks publication.

Releases include separate `SHA256SUMS[-configured].txt` and
`build-info[-configured].json` with app/server/runtime provenance. Release notes
explain credential variants, unsigned distribution, and manual validation limits.

## Validation

Automated checks cover default credential omission, explicit configured inputs,
release/version rules, addon URL policy, URL log redaction, update asset selection,
server startup/health, setup, management-origin checks, multiple synthetic account
selection, conflicts, parent exit, crashes, restart and configuration persistence.
Synthetic accounts are not real Telegram sessions.

Every CI package is extracted, its bundled resource checksums and credential
variant are verified (macOS Node is compared against the pinned input after
normalizing signatures on temporary copies), and the **server inside the package** is exercised. The
packaged desktop launcher is also run with `--streamgram-smoke <temporary-data>`
to check the Kotlin host can locate, start and stop its bundled child without
opening the app UI or touching normal user settings.

The Flatpak keeps upstream's network permission; sessions stay in its own config
container. The Node child runs inside that sandbox. CI imports/extracts the bundle
and tests its contents; **installed Flatpak sandbox behavior still needs the
manual check below**.

### Verified builds — 19 December 2026

| Platform | Automated installer and runtime checks |
| --- | --- |
| macOS arm64 | [Passed](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/runs/50519588229/job/155882080641) |
| macOS Intel | [Passed](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/runs/50519588229/job/155882080659) |
| Linux DEB, RPM, AppImage, Flatpak | [Passed](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/runs/50520635444) |
| Windows x64 MSI | [Passed](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/runs/50524924152) |

These are artifact-only builds of 0.1.44-beta. No release has been published by
this setup work. Local macOS builds with and without embedded credentials were
also produced and their packaged server/resources checked. The Mac app has been
smoke-tested by the user. Real-account playback and installed Flatpak sandbox
checks remain manual; the CI checks do not establish those results.

Before describing a release as fully tested, manually verify on each OS:

- Install and launch the actual package; official Nuvio can remain installed.
- Enable StreamGram, enter credentials for an unconfigured build, and log in to a
  real Telegram account. Confirm credentials are masked in a configured build.
- Search and play a stream in Nuvio, including seeking/range requests.
- Change accounts, disable/re-enable, close/reopen, and install an update; sessions
  remain available and stale addon entries disappear.
- On Flatpak, confirm the bundled child starts inside the sandbox, browser setup
  opens through the desktop portal, and local playback works.
- Verify real update installation and credential-variant preservation.

No real-account login or playback validation is claimed by the automated tests.

## Automatic upstream releases

[Sync Nuvio Desktop release](https://github.com/ohadhaviv92/Nuvio-Desktop-StreamGram/actions/workflows/sync-desktop-release.yml)
checks the latest published release of `NuvioMedia/NuvioDesktop` hourly at
minute 23 UTC. **Run workflow** on `Dev` performs the same check immediately.
GitHub releases marked as prereleases are excluded. A tag such as
`0.1.44-beta` qualifies when upstream publishes it as a regular release.

The sync skips commits already in `Dev`. For a new release it merges the exact
upstream tag, keeps the fork's entire `.github/workflows` directory, and checks
that the desktop version matches the tag and the upstream version code increased.
If the fork already used that code, the installer gets the next available code.
Review upstream workflow changes separately when packaging requirements change.

The sync pushes the merge and `streamgram-desktop-v<VERSION_NAME>` tag together,
then starts **Build Nuvio StreamGram Desktop** at that tag. The build uses the
backend and Telegram/TMDB secrets. Anyone can extract the bundled keys. Only a
successful full build publishes installers. The merge and tag remain if it fails.

- For a merge conflict or invalid version, the sync stops before pushing.
  Merge the upstream tag locally, resolve conflicts, check the version and
  follow the manual release steps above.
- For a failed build, rerun failed jobs in the build workflow. If dispatch
  failed, run the retry command printed in the sync log from the fork checkout.
  A source fix requires a new version and tag.

Run `bash scripts/test-streamgram-sync.sh` to test the sync using local Git
repositories and a simulated GitHub CLI. No release is published by the test.
