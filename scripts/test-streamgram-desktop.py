#!/usr/bin/env python3
"""Real packaged server tests; never connects a real Telegram account."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('preparer', ROOT / 'scripts/prepare-streamgram-desktop.py')
preparer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preparer)
RESOURCES = ROOT / 'build/streamgram-desktop' / preparer.host_target() / 'streamgram'


def free_port():
    with socket.socket() as server:
        server.bind(('127.0.0.1', 0))
        return server.getsockname()[1]


class EmbeddedServerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.home = Path(self.temp.name)
        self.port = free_port()
        self.process = None
        self.nonce = str(uuid.uuid4())

    def tearDown(self):
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=10)
            if self.process.stdin:
                self.process.stdin.close()
        self.temp.cleanup()

    def launch(self, account='', *, check_telegram=False):
        # Exercise the packaged checkTelegramConnection without contacting Telegram.
        stub = self.home / 'client.cjs'
        stub.write_text("""
const { TelegramNestService } = require(process.cwd() + '/server/dist/modules/telegram/telegram.service.js');
TelegramNestService.prototype.getClientForUser = async (token, session) => ({
    connected: session === 'synthetic-not-a-session',
    getMe: async () => {
        if (token !== 'synthetic-account-two') throw new Error('expired session');
        return {};
    }
});
""")
        args = ['--require', str(stub)] if check_telegram else []
        self.process = subprocess.Popen([str(RESOURCES / ('node.exe' if os.name == 'nt' else 'node')),
            *args, str(RESOURCES / 'desktop-bootstrap.cjs')],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=RESOURCES, env={**os.environ, 'NUVIO_SG_DATA': str(self.home), 'NUVIO_SG_PORT': str(self.port),
                'NUVIO_SG_CHECK_TELEGRAM': '1' if check_telegram else '0', 'NUVIO_SG_NONCE': self.nonce,
                'NUVIO_SG_LAN': '0', 'STREAMGRAM_ADDON_ACCOUNT_TOKEN': account})

    def state(self, expected):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                state = json.loads((self.home / 'state.json').read_text())
                if state['phase'] == expected and state.get('nonce') == self.nonce and state.get('pid') == self.process.pid:
                    self.assertEqual(state['nonce'], self.nonce)
                    self.assertEqual(state['pid'], self.process.pid)
                    return state
                if state['phase'] == 'failed' and expected != 'failed':
                    self.fail(state.get('error', 'Server startup failed'))
            except (FileNotFoundError, json.JSONDecodeError):
                pass
            time.sleep(.1)
        self.fail('Timed out waiting for ' + expected)

    def get(self, route, headers=None):
        request = urllib.request.Request(f'http://127.0.0.1:{self.port}{route}', headers=headers or {})
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.read()

    def stop(self):
        self.process.stdin.write(b'{"action":"stop"}\n')
        self.process.stdin.flush()
        self.assertEqual(self.process.wait(timeout=10), 0)
        self.process.stdin.close()

    def seed(self, tokens):
        data = self.home / 'data'
        data.mkdir(exist_ok=True)
        (data / 'config.json').write_text(json.dumps({'users': {token: {'token': token, 'phone': '+10000001234',
            'sessionString': 'synthetic-not-a-session'} for token in tokens}}))

    def test_startup_checks_only_the_selected_account(self):
        tokens = ['synthetic-account-one', 'synthetic-account-two']
        self.seed(tokens)
        config = self.home / 'data/config.json'
        config.write_text(json.dumps({**json.loads(config.read_text()), 'telegram': {'apiId': 123, 'apiHash': 'a' * 32}}))
        for account, expected in [('', 'skipped'), ('missing', 'skipped'), (tokens[0], 'failed'),
                                  (tokens[1], 'connected'), ('', 'connected')]:
            if not account and expected == 'connected':
                data = json.loads(config.read_text())
                del data['users'][tokens[0]]
                config.write_text(json.dumps(data))
            self.nonce = str(uuid.uuid4())
            self.launch(account, check_telegram=True)
            state = self.state('running')
            deadline = time.monotonic() + 5
            while state['telegramStartup'] == 'pending' and time.monotonic() < deadline:
                time.sleep(.1)
                state = self.state('running')
            self.assertEqual(state['telegramStartup'], expected)
            self.assertNotIn('synthetic-not-a-session', json.dumps(state))
            self.stop()

    def test_setup_health_parent_exit_and_restart_preserves_configuration(self):
        self.seed([])
        self.launch(check_telegram=True)
        self.assertEqual(self.state('running')['addonStatus'], 'no-account')
        self.assertEqual(self.state('running')['telegramStartup'], 'skipped')
        self.assertEqual(json.loads(self.get('/health'))['status'], 'healthy')
        self.assertIn(b'<!doctype html>', self.get('/').lower())
        self.assertTrue((self.home / 'data/config.json').exists())
        before = (self.home / 'data/config.json').read_bytes()
        # EOF models the desktop host exiting, also on Windows.
        self.process.stdin.close()
        self.assertEqual(self.process.wait(timeout=10), 0)
        self.assertFalse((self.home / 'addon.json').exists())
        self.nonce = str(uuid.uuid4())
        self.launch()
        self.state('running')
        self.assertEqual(before, (self.home / 'data/config.json').read_bytes())
        self.stop()

    def test_account_selection_and_loopback_manifest(self):
        tokens = ['synthetic-account-one', 'synthetic-account-two']
        self.seed(tokens)
        self.launch()
        self.assertEqual(self.state('running')['addonStatus'], 'selection-required')
        self.stop()
        self.nonce = str(uuid.uuid4())
        self.launch(tokens[1])
        state = self.state('running')
        self.assertEqual(state['addonStatus'], 'ready')
        self.assertEqual(state['manifestUrl'], f'http://127.0.0.1:{self.port}/{tokens[1]}/manifest.json')
        self.assertEqual(len(state['accounts']), 2)
        self.assertIn('stream', json.loads(self.get(f'/{tokens[1]}/manifest.json'))['resources'])
        self.assertNotIn('+10000001234', json.dumps(state))
        self.stop()
        self.assertFalse((self.home / 'addon.json').exists())

    def test_port_conflict_reports_failure_without_adopting_server(self):
        with socket.socket() as server:
            server.bind(('127.0.0.1', self.port))
            server.listen()
            self.launch()
            state = self.state('failed')
            self.assertIn('Port', state['error'])
            self.assertIn('in use', state['error'])
            self.assertIsNone(state['manifestUrl'])
            self.assertNotEqual(self.process.wait(timeout=10), 0)

    def test_foreign_origin_cannot_access_setup(self):
        self.launch()
        self.state('running')
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.get('/embedded/addon', {'Origin': 'https://foreign.example'})
        self.assertEqual(caught.exception.code, 403)
        caught.exception.close()
        self.stop()

    def test_crash_and_relaunch_do_not_lose_sessions(self):
        self.seed(['synthetic-account'])
        self.launch()
        self.state('running')
        before = (self.home / 'data/config.json').read_bytes()
        self.process.kill(); self.process.wait(timeout=10); self.process.stdin.close()
        self.nonce = str(uuid.uuid4())
        self.launch()
        self.state('running')
        self.assertEqual(before, (self.home / 'data/config.json').read_bytes())
        self.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--resources', type=Path)
    args, rest = parser.parse_known_args()
    if args.resources:
        RESOURCES = args.resources.resolve()
    unittest.main(argv=[__file__, *rest])
