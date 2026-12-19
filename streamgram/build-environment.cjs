'use strict';
// Only this allowlist can enter Node's environment from bundled build settings.
// Empty values deliberately clear inherited credentials in builds that opt out.
function applyBuildEnvironment(resources, env = process.env) {
  const config = require('node:fs').readFileSync(require('node:path').join(resources, 'build-environment.json'), 'utf8');
  const values = JSON.parse(config);
  for (const key of ['TELEGRAM_API_ID', 'TELEGRAM_API_HASH', 'TMDB_BEARER_TOKEN', 'STREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS']) {
    env[key] = values[key] || '';
  }
  env.STREAMGRAM_EMBEDDED = '1';
}
module.exports = { applyBuildEnvironment };
