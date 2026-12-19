#!/usr/bin/env python3
"""Prepare verified, offline desktop resources. Requires Python 3.12+."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'build/streamgram-desktop'


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def download(url, checksum, cache):
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / checksum
    if target.is_file() and digest(target) == checksum:
        return target
    partial = target.with_suffix('.tmp')
    try:
        request = urllib.request.Request(url, headers={'User-Agent': 'Nuvio-StreamGram-Build'})
        with urllib.request.urlopen(request, timeout=120) as response, partial.open('wb') as dest:
            shutil.copyfileobj(response, dest)
        if digest(partial) != checksum:
            raise ValueError('SHA-256 mismatch for ' + url)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def host_target():
    system = {'Darwin': 'darwin', 'Windows': 'win', 'Linux': 'linux'}[platform.system()]
    arch = {'arm64': 'arm64', 'aarch64': 'arm64', 'AMD64': 'x64', 'x86_64': 'x64'}[platform.machine()]
    return f'{system}-{arch}'


def safe_path(name):
    # Reject Windows separators too, even when preparing on a Unix host.
    path = Path(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
        raise ValueError('Unsafe archive member: ' + name)


def build_config():
    spec = importlib.util.spec_from_file_location('sg_config', ROOT / 'scripts/streamgram-build-config.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_config(os.environ)


def prepare(target):
    config = build_config()  # Fail before downloads when configured inputs are missing.
    versions = json.loads((ROOT / 'streamgram/desktop-versions.json').read_text())
    runtime = versions['node']['targets'][target]
    cache = OUTPUT / 'downloads'
    server = download(versions['streamgram']['url'], versions['streamgram']['sha256'], cache)
    node = download(f"https://nodejs.org/dist/v{versions['node']['version']}/{runtime['archive']}", runtime['sha256'], cache)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as temporary:
        resources = Path(temporary) / 'streamgram'
        app = resources / 'server'
        app.mkdir(parents=True)
        with tarfile.open(server) as archive:
            for member in archive.getmembers():
                safe_path(member.name)
                if not (member.isfile() or member.isdir()):
                    raise ValueError('Server archive contains a link or special file')
            archive.extractall(app, filter='data')
        # Gradle/Ant excludes VCS metadata during resource copying. It is not a
        # runtime dependency; omit it before generating the resource inventory.
        for metadata_file in app.rglob('.gitattributes'):
            metadata_file.unlink()
        metadata = json.loads((app / 'streamgram-release.json').read_text())
        for key in ('version', 'commit'):
            if metadata[key] != versions['streamgram'][key]:
                raise ValueError('StreamGram source pin mismatch: ' + key)
        executable = resources / ('node.exe' if target.startswith('win-') else 'node')
        # Extract only the runtime executable and its full license, not npm or headers.
        if runtime['archive'].endswith('.zip'):
            with zipfile.ZipFile(node) as archive:
                prefix = runtime['archive'].removesuffix('.zip')
                executable.write_bytes(archive.read(prefix + '/node.exe'))
                (resources / 'NODE_LICENSE').write_bytes(archive.read(prefix + '/LICENSE'))
        else:
            with tarfile.open(node) as archive:
                prefix = runtime['archive'].removesuffix('.tar.gz')
                executable.write_bytes(archive.extractfile(prefix + '/bin/node').read())
                (resources / 'NODE_LICENSE').write_bytes(archive.extractfile(prefix + '/LICENSE').read())
        executable.chmod(0o755)
        for name in ('desktop-bootstrap.cjs', 'build-environment.cjs', 'DESKTOP-NOTICES.md', 'desktop-versions.json'):
            shutil.copyfile(ROOT / 'streamgram' / name, resources / name)
        shutil.copytree(ROOT / 'streamgram/licenses', resources / 'licenses')
        config_path = resources / 'build-environment.json'
        config_path.write_text(json.dumps(config) + '\n')
        config_path.chmod(0o600)
        (resources / 'build.json').write_text(json.dumps({'target': target, 'configured': os.environ.get('STREAMGRAM_BUNDLE_CREDENTIALS') == '1', 'node': versions['node']['version']}) + '\n')
        packages = []
        for package in sorted((app / 'node_modules').rglob('package.json')):
            content = json.loads(package.read_text())
            if 'name' in content and 'version' in content:
                packages.append({key: content.get(key, 'SEE PACKAGE NOTICES') for key in ('name', 'version', 'license')} | {'path': package.relative_to(resources).as_posix()})
        (resources / 'dependencies.json').write_text(json.dumps(packages, indent=2) + '\n')
        for file in resources.rglob('*'):
            if file.is_symlink():
                raise ValueError('Unexpected resource symlink')
            if file != executable and file.suffix.lower() in ('.node', '.so', '.dll', '.dylib', '.exe'):
                raise ValueError('Unexpected platform dependency binary: ' + str(file))
        hashes = {p.relative_to(resources).as_posix(): digest(p) for p in sorted(resources.rglob('*')) if p.is_file()}
        (resources / 'integrity.json').write_text(json.dumps(hashes, indent=2) + '\n')
        destination = OUTPUT / target / 'streamgram'
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            shutil.rmtree(destination)
        shutil.move(resources, destination)
    print(f"Prepared StreamGram {metadata['version']} / Node {versions['node']['version']} / {target}; {len(packages)} packages")
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', default=host_target(), choices=('darwin-arm64', 'darwin-x64', 'linux-x64', 'win-x64'))
    prepare(parser.parse_args().target)
