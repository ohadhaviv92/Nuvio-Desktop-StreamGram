#!/usr/bin/env python3
"""Decode allowlisted client configuration without printing credential values."""
import base64
import json
import os
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
ALLOWED = {'NUVIO_SUPABASE_URL', 'NUVIO_SUPABASE_ANON_KEY', 'NUVIO_SUPABASE_FALLBACK_URL',
           'TRAKT_CLIENT_ID', 'TRAKT_CLIENT_SECRET', 'MDBLIST_CLIENT_ID', 'TMDB_API_KEY'}


def validate(values):
    if not all(values.get(key) for key in ('NUVIO_SUPABASE_URL', 'NUVIO_SUPABASE_ANON_KEY')):
        raise ValueError('NUVIO_SUPABASE_URL and NUVIO_SUPABASE_ANON_KEY are required for Nuvio login/catalogs')
    url = urlparse(values['NUVIO_SUPABASE_URL'].replace('\\:', ':'))
    if url.scheme != 'https' or not url.hostname:
        raise ValueError('NUVIO_SUPABASE_URL must be an HTTPS URL')
    key = values['NUVIO_SUPABASE_ANON_KEY']
    if key.startswith('sb_secret_'):
        raise ValueError('Never bundle a privileged Supabase key')
    if key.count('.') == 2:
        try:
            payload = key.split('.')[1]
            role = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))['role']
        except Exception as error:
            raise ValueError('Invalid Supabase client key') from error
        if role != 'anon':
            raise ValueError('Never bundle a privileged Supabase key; use the anon client key')
    elif not key.startswith('sb_publishable_'):
        raise ValueError('Use a Supabase anon JWT or publishable client key')


def configure():
    encoded = os.environ.get('LOCAL_PROPERTIES_BASE64', '')
    if not encoded:
        raise ValueError('Set the NUVIO_DESKTOP_LOCAL_PROPERTIES_BASE64 Actions secret')
    text = base64.b64decode(encoded, validate=True).decode()
    values = {}
    for line in text.splitlines():
        key, separator, value = line.partition('=')
        if separator and key.strip() in ALLOWED:
            values[key.strip()] = value.strip()
    validate(values)
    # Telemetry is optional and only configured for the fork when explicitly supplied.
    if os.environ.get('SENTRY_DESKTOP_DSN'):
        values['SENTRY_DESKTOP_DSN'] = os.environ['SENTRY_DESKTOP_DSN']
    file = ROOT / 'local.properties'
    file.write_text(''.join(f'{key}={value}\n' for key, value in values.items()))
    file.chmod(0o600)
    print('Validated Nuvio backend client configuration; optional integrations may be unset.')


if __name__ == '__main__':
    try:
        configure()
    except (ValueError, UnicodeError) as error:
        raise SystemExit(str(error))
