#!/usr/bin/env python3
"""Verify packaged runtime resources, then launch the actual packaged server."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def verify(root, smoke=True, launcher=True):
    candidates = [p.parent for p in root.rglob('integrity.json') if p.parent.name == 'streamgram' and (p.parent / 'build.json').is_file()]
    if len(candidates) != 1:
        raise ValueError('Expected exactly one bundled StreamGram runtime')
    resources = candidates[0]
    hashes = json.loads((resources / 'integrity.json').read_text())
    for name, expected in hashes.items():
        file = resources / name
        if not file.is_relative_to(resources) or '..' in Path(name).parts or file.is_symlink() or not file.is_file():
            raise ValueError('Invalid/missing bundled resource: ' + name)
        with file.open('rb') as source:
            actual = hashlib.file_digest(source, 'sha256').hexdigest()
        if actual != expected:
            raise ValueError('Packaged resource checksum mismatch: ' + name)
    build = json.loads((resources / 'build.json').read_text())
    configured = os.environ.get('STREAMGRAM_BUNDLE_CREDENTIALS', '0') == '1'
    if build['configured'] != configured:
        raise ValueError('Packaged credential variant does not match the requested build')
    config = json.loads((resources / 'build-environment.json').read_text())
    keys = ('TELEGRAM_API_ID', 'TELEGRAM_API_HASH', 'TMDB_BEARER_TOKEN')
    if any(bool(config.get(key)) != configured for key in keys):
        raise ValueError('Packaged credentials do not match the requested variant')
    spec = importlib.util.spec_from_file_location('preparer', ROOT / 'scripts/prepare-streamgram-desktop.py')
    preparer = importlib.util.module_from_spec(spec); spec.loader.exec_module(preparer)
    if build['target'] != preparer.host_target():
        raise ValueError('Packaged runtime does not match the verification runner')
    print('Verified bundled resources, licenses, dependency inventory and credential variant.')
    if smoke:
        subprocess.run([os.sys.executable, str(ROOT / 'scripts/test-streamgram-desktop.py'), '--resources', str(resources)], check=True)
        if not launcher: return
        launchers = [p for p in root.rglob('NuvioStreamGram*') if p.is_file() and (
            (p.name == 'NuvioStreamGram' and p.parent.name in ('bin', 'MacOS')) or p.name == 'NuvioStreamGram.exe')]
        if len(launchers) != 1:
            raise ValueError('Expected exactly one packaged desktop launcher')
        with tempfile.TemporaryDirectory(prefix='streamgram-host-smoke-') as data:
            subprocess.run([str(launchers[0]), '--streamgram-smoke', data], check=True, timeout=90)


def verify_package(package):
    with tempfile.TemporaryDirectory(prefix='streamgram-package-') as temporary:
        stage = Path(temporary)
        if package.suffix == '.dmg':
            mount = stage / 'mount'; mount.mkdir()
            subprocess.run(['hdiutil', 'attach', str(package), '-readonly', '-nobrowse', '-mountpoint', str(mount)], check=True, stdout=subprocess.DEVNULL)
            try: verify(mount)
            finally: subprocess.run(['hdiutil', 'detach', str(mount)], check=True, stdout=subprocess.DEVNULL)
            return
        if package.suffix == '.msi':
            subprocess.run(['msiexec.exe', '/a', str(package), '/qn', f'TARGETDIR={stage}'], check=True)
        elif package.suffix == '.deb':
            subprocess.run(['dpkg-deb', '-x', str(package), str(stage)], check=True)
        elif package.suffix == '.rpm':
            archive = subprocess.Popen(['rpm2cpio', str(package)], stdout=subprocess.PIPE)
            try:
                subprocess.run(['cpio', '-id', '--quiet'], stdin=archive.stdout, cwd=stage, check=True)
            finally:
                archive.stdout.close()
                if archive.wait() != 0: raise ValueError('RPM extraction failed')
        elif package.suffix == '.AppImage':
            subprocess.run([str(package), '--appimage-extract'], cwd=stage, check=True, stdout=subprocess.DEVNULL)
        elif package.suffix == '.flatpak':
            repo = stage / 'repo'
            subprocess.run(['ostree', f'--repo={repo}', 'init', '--mode=archive'], check=True)
            subprocess.run(['flatpak', 'build-import-bundle', str(repo), str(package)], check=True)
            refs = subprocess.check_output(['ostree', f'--repo={repo}', 'refs'], text=True).splitlines()
            app = next(ref for ref in refs if ref.startswith('app/'))
            extracted = stage / 'extracted'
            subprocess.run(['ostree', f'--repo={repo}', 'checkout', '--user-mode', app, str(extracted)], check=True)
            verify(extracted)
            return
        else:
            raise ValueError('Unsupported package format')
        verify(stage)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--root', type=Path)
    group.add_argument('--package', type=Path)
    args = parser.parse_args()
    if args.package: verify_package(args.package.resolve())
    else: verify(args.root.resolve(), launcher=False)
