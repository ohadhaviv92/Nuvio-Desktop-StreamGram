#!/usr/bin/env python3
"""Build the desktop installer with or without StreamGram env credentials."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def build_request(args, env, target):
    result = dict(env)
    # Explicitly opt out even if the caller's shell happens to contain credentials.
    result['STREAMGRAM_BUNDLE_CREDENTIALS'] = '1' if args.with_credentials else '0'
    if args.env_file:
        result['STREAMGRAM_ENV_FILE'] = str(args.env_file.resolve())
    formats = {'darwin': ('dmg',), 'win': ('msi',), 'linux': ('deb', 'rpm', 'appimage')}
    system = target.split('-')[0]
    selected = args.format or formats[system][0]
    if selected not in formats[system]:
        raise ValueError(f'Format {selected} cannot be built on this host; use a matching OS or GitHub Actions')
    task = {'dmg': 'packageReleaseDmg', 'msi': 'packageReleaseMsi', 'deb': 'packageReleaseDeb',
            'rpm': 'packageReleaseRpm', 'appimage': 'packageReleaseAppImage'}[selected]
    return result, task


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    mode = result.add_mutually_exclusive_group()
    mode.add_argument('--with-credentials', action='store_true', help='Read streamgram.env.local and/or allowlisted environment variables')
    mode.add_argument('--without-credentials', action='store_true', help='Omit build credentials (default); users enter them in StreamGram setup')
    result.add_argument('--env-file', type=Path, help='Use a different private env file with --with-credentials')
    result.add_argument('--format', choices=('dmg', 'msi', 'deb', 'rpm', 'appimage'), help='Default: DMG on macOS, MSI on Windows, DEB on Linux')
    result.add_argument('gradle_args', nargs=argparse.REMAINDER, help='Extra Gradle arguments after --')
    return result


def main():
    args = parser().parse_args()
    spec = importlib.util.spec_from_file_location('preparer', ROOT / 'scripts/prepare-streamgram-desktop.py')
    preparer = importlib.util.module_from_spec(spec); spec.loader.exec_module(preparer)
    target = preparer.host_target()
    try:
        env, task = build_request(args, os.environ, target)
    except ValueError as error:
        raise SystemExit(str(error))
    # The preparer validates configured values before Gradle is started, and never
    # logs their contents. Use the same explicit variant for both build stages.
    subprocess.run([sys.executable, str(ROOT / 'scripts/prepare-streamgram-desktop.py'), '--target', target], cwd=ROOT, env=env, check=True)
    extra = args.gradle_args[1:] if args.gradle_args[:1] == ['--'] else args.gradle_args
    wrapper = ROOT / ('gradlew.bat' if os.name == 'nt' else 'gradlew')
    command = [str(wrapper), ':composeApp:' + task, '-Pcompose.desktop.packaging.checkJdkVendor=false', '--no-configuration-cache', *extra]
    print('Building ' + ('configured' if args.with_credentials else 'unconfigured') + ' ' + target + ' installer.', flush=True)
    # Windows batch wrappers require cmd.exe. No credential values enter arguments.
    if os.name == 'nt':
        command = ['cmd.exe', '/d', '/c', *command]
    subprocess.run(command, cwd=ROOT, env=env, check=True)


if __name__ == '__main__':
    main()
