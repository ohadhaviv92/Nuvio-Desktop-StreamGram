#!/usr/bin/env python3
"""Validate a fork build request and emit GitHub Actions metadata."""
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def metadata(env):
    values = dict(line.split('=', 1) for line in (ROOT / 'composeApp/Configuration/DesktopVersion.properties').read_text().splitlines() if '=' in line)
    version = values['VERSION_NAME'].strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?', version):
        raise ValueError('Invalid desktop VERSION_NAME')
    if int(values['VERSION_CODE']) < 1:
        raise ValueError('VERSION_CODE must be positive')
    mode, target = env.get('BUILD_MODE') or 'artifact', env.get('BUILD_TARGET') or 'all'
    tag = 'streamgram-desktop-v' + version
    if env.get('GITHUB_REF_TYPE') == 'tag':
        if env.get('GITHUB_REF_NAME') != tag:
            raise ValueError('Release tag must match DesktopVersion.properties')
        mode, target = 'publish', 'all'
    if mode not in ('artifact', 'draft', 'publish') or target not in ('all', 'macos', 'windows', 'linux'):
        raise ValueError('Invalid release mode or platform')
    if mode != 'artifact':
        if target != 'all':
            raise ValueError('Draft/publish releases require all platforms')
        if env.get('GITHUB_REF_TYPE') != 'tag' and env.get('GITHUB_REF_NAME') != env.get('DEFAULT_BRANCH', 'Dev'):
            raise ValueError('Dispatch draft/publish releases from the default branch')
    configured = env.get('STREAMGRAM_BUNDLE_CREDENTIALS', '0') == '1'
    return {'version': version, 'asset_version': version + ('-configured' if configured else ''), 'tag': tag, 'mode': mode, 'target': target,
            'suffix': '-configured' if configured else '', 'variant': 'configured' if configured else 'unconfigured'}


if __name__ == '__main__':
    try:
        result = metadata(os.environ)
    except ValueError as error:
        raise SystemExit(str(error))
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with open(output, 'a') as file:
            file.write(''.join(f'{key}={value}\n' for key, value in result.items()))
    pins = json.loads((ROOT / 'streamgram/desktop-versions.json').read_text())
    commit = os.environ.get('GITHUB_SHA') or subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    notes = (f"Nuvio StreamGram Desktop {result['version']}\n\nApp source: {commit}\n"
             f"StreamGram: {pins['streamgram']['version']} ({pins['streamgram']['commit']})\nNode: {pins['node']['version']}\n\n"
             'Installers bundle StreamGram and Node; no separate server installation is needed.\n'
             'Assets ending in -configured include Telegram/TMDB build credentials, extractable by recipients. '
             'Other assets ask for credentials on the local StreamGram setup page.\n'
             'Desktop packages are unsigned; macOS packages are not notarized.\n'
             'Automated runtime/package checks do not establish real Telegram login or media playback validation. '
             'See STREAMGRAM-DESKTOP.md for the manual checklist and third-party notices.\n')
    (ROOT / 'release-notes.md').write_text(notes)
    print(json.dumps(result))
