'use strict';
// This process belongs to the desktop app. Only private state crosses the bridge.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const readline = require('node:readline');
const { createRequire } = require('node:module');
const { applyBuildEnvironment } = require('./build-environment.cjs');
const versions = require('./desktop-versions.json');
const home = process.env.NUVIO_SG_DATA;
const nonce = process.env.NUVIO_SG_NONCE;
const port = Number(process.env.NUVIO_SG_PORT || 8770);
if (!home || !path.isAbsolute(home) || !nonce || !Number.isInteger(port) || port < 1024 || port > 65535) {
  throw new Error('Invalid embedded host configuration');
}
process.umask(0o077);
fs.mkdirSync(home, { recursive: true, mode: 0o700 });
const addonFile = path.join(home, 'addon.json');
const stateFile = path.join(home, 'state.json');
const began = performance.now();
let app, closing = false, timer;
let state = { nonce, pid: process.pid, phase: 'starting', version: versions.streamgram.version, node: process.version };
function publish(patch) {
  state = { ...state, ...patch, updatedAt: Date.now(), rssMiB: Math.round(process.memoryUsage().rss / 1048576) };
  fs.writeFileSync(stateFile + '.tmp', JSON.stringify(state), { mode: 0o600 });
  fs.renameSync(stateFile + '.tmp', stateFile);
}
function safeError(error) {
  if (error?.code === 'EADDRINUSE' || String(error?.message).includes('EADDRINUSE')) {
    return `Port ${port} is in use. Stop the other local server, then restart StreamGram.`;
  }
  if (['EACCES', 'EPERM'].includes(error?.code)) return 'StreamGram cannot access its storage or local port. Check app permissions.';
  return 'StreamGram could not start or lost its connection. Restart it; check app storage and the bundled runtime.';
}
function snapshot() {
  let addon = { status: 'no-account', manifestUrl: null }, accounts = [];
  try { addon = JSON.parse(fs.readFileSync(addonFile, 'utf8')); } catch {}
  try {
    const config = JSON.parse(fs.readFileSync(path.join(home, 'data/config.json'), 'utf8'));
    accounts = Object.entries(config.users || {}).filter(([, user]) => user.sessionString).map(([id, user], i) => ({
      id, label: user.name || (user.phone ? `Telegram •••${String(user.phone).slice(-4)}` : `Account ${i + 1}`),
    }));
  } catch {}
  // Public URL can be changed in setup. The desktop handoff always uses loopback.
  let manifestUrl = null;
  try {
    const pathname = new URL(addon.manifestUrl).pathname;
    if (/^\/[A-Za-z0-9_-]+\/manifest\.json$/.test(pathname)) manifestUrl = `http://127.0.0.1:${port}${pathname}`;
  } catch {}
  return { addonStatus: addon.status, manifestUrl, accounts };
}
// Decide before loading Nest so first-time users don't wait for HTTP startup.
function startupAccount() {
  if (process.env.NUVIO_SG_CHECK_TELEGRAM !== '1') return null;
  try {
    const { telegram, users } = JSON.parse(fs.readFileSync(path.join(home, 'data/config.json'), 'utf8'));
    if (!(Number(telegram?.apiId || process.env.TELEGRAM_API_ID) > 0) ||
        !(telegram?.apiHash?.trim() || process.env.TELEGRAM_API_HASH?.trim())) return null;
    const accounts = Object.values(users || {}).filter(user => user.token && user.sessionString);
    const selected = process.env.STREAMGRAM_ADDON_ACCOUNT_TOKEN;
    return selected ? accounts.find(user => user.token === selected) : accounts.length === 1 ? accounts[0] : null;
  } catch { return null; }
}
async function checkStartupConnection(load, account) {
  let connected = false;
  try {
    const { TelegramNestService } = load('./dist/modules/telegram/telegram.service.js');
    connected = await app.get(TelegramNestService).checkTelegramConnection(account.token, account.sessionString);
  } catch { /* A failed probe must not stop the local server. */ }
  if (!closing) publish({ telegramStartup: connected ? 'connected' : 'failed' });
}
function healthy() {
  return new Promise(resolve => {
    if (!app?.getHttpServer().listening) return resolve(false);
    const request = http.get(`http://127.0.0.1:${port}/health`, { timeout: 2000, agent: false }, response => {
      let body = '';
      response.on('data', chunk => { if (body.length < 8192) body += chunk; });
      response.on('end', () => { try { resolve(response.statusCode === 200 && JSON.parse(body).status === 'healthy'); } catch { resolve(false); } });
      response.on('error', () => resolve(false));
    });
    request.on('timeout', () => request.destroy());
    request.on('error', () => resolve(false));
  });
}
async function shutdown(exitCode = 0, error) {
  if (closing) return;
  closing = true;
  clearInterval(timer);
  publish({ phase: error ? 'failed' : 'stopping', error: error || null, manifestUrl: null, accounts: [] });
  // Bound shutdown even if a Telegram connection does not close cooperatively.
  const deadline = setTimeout(() => process.exit(exitCode), 5000);
  try { if (app) await app.close(); } catch {}
  fs.rmSync(addonFile, { force: true });
  if (!error) publish({ phase: 'stopped' });
  clearTimeout(deadline);
  process.exit(exitCode);
}
async function initialize() {
  fs.rmSync(addonFile, { force: true });
  applyBuildEnvironment(__dirname);
  Object.assign(process.env, {
    NODE_ENV: 'production', STREAMGRAM_EMBEDDED: '1',
    DATA_DIR: path.join(home, 'data'), STREAMGRAM_ADDON_EXPORT_FILE: addonFile,
    HOST: process.env.NUVIO_SG_LAN === '1' ? '0.0.0.0' : '127.0.0.1',
    PORT: String(port), PUBLIC_URL: `http://127.0.0.1:${port}`,
  });
  const account = startupAccount();
  publish({ phase: 'starting', manifestUrl: null, telegramStartup: account ? 'pending' : 'skipped' });
  const load = createRequire(path.join(__dirname, 'server/package.json'));
  const { startStreamGram } = load('./dist/bootstrap.js');
  app = await startStreamGram({ embedded: true });
  if (closing) { await app.close(); return; }
  if (!await healthy()) throw new Error('Health check failed');
  publish({ phase: 'running', startupSeconds: Math.round((performance.now() - began) / 10) / 100, ...snapshot() });
  if (account && state.manifestUrl && state.addonStatus === 'ready') {
    void checkStartupConnection(load, account);
  } else if (account) {
    publish({ telegramStartup: 'skipped' });
  }
  let checking = false;
  timer = setInterval(async () => {
    if (checking || closing) return;
    checking = true;
    try {
      if (!await healthy()) await shutdown(1, safeError());
      else publish(snapshot());
    } catch { await shutdown(1, safeError()); }
    finally { checking = false; }
  }, 1000);
}
// The stdin pipe closes when the parent dies, including on Windows.
const commands = readline.createInterface({ input: process.stdin });
commands.on('line', line => {
  try { if (JSON.parse(line).action === 'stop') void shutdown(); } catch {}
});
commands.on('close', () => { void shutdown(); });
process.on('SIGTERM', () => { void shutdown(); });
process.on('SIGINT', () => { void shutdown(); });
process.on('uncaughtException', error => { void shutdown(1, safeError(error)); });
process.on('unhandledRejection', error => { void shutdown(1, safeError(error)); });
initialize().catch(error => { void shutdown(1, safeError(error)); });
