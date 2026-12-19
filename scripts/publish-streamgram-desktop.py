#!/usr/bin/env python3
"""Publish verified CI assets only; never move an existing release tag."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def gh(*args):
    return subprocess.check_output(['gh', *args], text=True).strip()


def publish():
    folder = ROOT / 'release'
    version, suffix = os.environ['RELEASE_VERSION'], os.environ.get('ASSET_SUFFIX', '')
    tag, commit = os.environ['RELEASE_TAG'], os.environ['GITHUB_SHA']
    mode = os.environ['RELEASE_MODE']
    names = [f'NuvioStreamGram-{platform}-{arch}-{version}{suffix}.{ext}' for platform, arch, ext in (
        ('macOS', 'arm64', 'dmg'), ('macOS', 'x86_64', 'dmg'), ('Windows', 'x64', 'msi'),
        ('Linux', 'x86_64', 'deb'), ('Linux', 'x86_64', 'rpm'), ('Linux', 'x86_64', 'flatpak'),
        ('Linux', 'x86_64', 'AppImage'), ('Linux', 'x86_64', 'AppImage.zsync'))]
    if not all((folder / name).is_file() for name in names):
        raise ValueError('Missing release assets; refusing to publish a partial matrix')
    checksum = folder / f'SHA256SUMS{suffix}.txt'
    checksum.write_text(''.join(f'{hashlib.sha256((folder / name).read_bytes()).hexdigest()}  {name}\n' for name in names))
    pins = json.loads((ROOT / 'streamgram/desktop-versions.json').read_text())
    info = folder / f'build-info{suffix}.json'
    info.write_text(json.dumps({'appCommit': commit, 'streamgram': pins['streamgram'], 'node': pins['node'],
        'configured': bool(suffix), 'run': os.environ['GITHUB_RUN_ID']}, indent=2) + '\n')
    assets = [str(folder / name) for name in names] + [str(checksum), str(info)]
    existing = subprocess.run(['gh', 'release', 'view', tag, '--json', 'isDraft'], capture_output=True, text=True)
    # Check the peeled tag commit rather than target_commitish (which can be a branch name).
    tag_exists = subprocess.run(['git', 'rev-parse', '--verify', 'refs/tags/' + tag], capture_output=True).returncode == 0
    if tag_exists:
        target = subprocess.check_output(['git', 'rev-list', '-n', '1', tag], text=True).strip()
        if target != commit:
            raise ValueError('Existing release tag points to a different source commit')
    if existing.returncode == 0:
        if not tag_exists:
            raise ValueError('Existing release has no verifiable local tag')
        if json.loads(existing.stdout)['isDraft'] != (mode == 'draft'):
            raise ValueError('Existing release visibility differs; change it explicitly in GitHub')
        subprocess.run(['gh', 'release', 'upload', tag, '--clobber', *assets], check=True)
    else:
        args = ['gh', 'release', 'create', tag, '--target', commit, '--title', f'Nuvio StreamGram Desktop {version}',
                '--notes-file', str(ROOT / 'release-notes.md'), *assets]
        if mode == 'draft': args.append('--draft')
        if '-' in version: args.append('--prerelease')
        subprocess.run(args, check=True)


if __name__ == '__main__':
    publish()
