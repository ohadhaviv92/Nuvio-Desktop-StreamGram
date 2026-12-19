#!/usr/bin/env python3
import base64
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / file)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


metadata = load('metadata', 'desktop-release-metadata.py')
config = load('backend_config', 'configure-desktop-fork.py')
builder = load('desktop_builder', 'build-streamgram-desktop.py')


class ReleasePolicyTest(unittest.TestCase):
    def test_manual_default_is_unconfigured_artifact(self):
        result = metadata.metadata({})
        self.assertEqual(result['mode'], 'artifact')
        self.assertEqual(result['suffix'], '')
        self.assertEqual(result['target'], 'all')

    def test_configured_asset_version_is_separate_from_app_version(self):
        result = metadata.metadata({'STREAMGRAM_BUNDLE_CREDENTIALS': '1'})
        self.assertEqual(result['asset_version'], result['version'] + '-configured')
        self.assertEqual(result['tag'], 'streamgram-desktop-v' + result['version'])

    def test_tag_must_match_version(self):
        with self.assertRaises(ValueError):
            metadata.metadata({'GITHUB_REF_TYPE': 'tag', 'GITHUB_REF_NAME': 'streamgram-desktop-v99.99.99'})
        expected = metadata.metadata({})['tag']
        result = metadata.metadata({'GITHUB_REF_TYPE': 'tag', 'GITHUB_REF_NAME': expected})
        self.assertEqual((result['mode'], result['target']), ('publish', 'all'))

    def test_publication_requires_all_platforms_and_default_branch(self):
        for env in ({'BUILD_MODE': 'publish', 'BUILD_TARGET': 'macos'},
                    {'BUILD_MODE': 'draft', 'GITHUB_REF_NAME': 'feature/unreviewed', 'DEFAULT_BRANCH': 'Dev'}):
            with self.assertRaises(ValueError): metadata.metadata(env)
        self.assertEqual(metadata.metadata({'BUILD_MODE': 'draft', 'GITHUB_REF_NAME': 'Dev'})['mode'], 'draft')

    def test_build_helper_explicitly_omits_inherited_credentials_by_default(self):
        env, task = builder.build_request(builder.parser().parse_args([]), {'STREAMGRAM_BUNDLE_CREDENTIALS': '1'}, 'darwin-arm64')
        self.assertEqual(env['STREAMGRAM_BUNDLE_CREDENTIALS'], '0')
        self.assertEqual(task, 'packageReleaseDmg')

    def test_build_helper_uses_the_same_opt_in_for_each_platform(self):
        for target, expected in (('darwin-arm64', 'packageReleaseDmg'), ('win-x64', 'packageReleaseMsi'), ('linux-x64', 'packageReleaseDeb')):
            env, task = builder.build_request(builder.parser().parse_args(['--with-credentials']), {}, target)
            self.assertEqual(env['STREAMGRAM_BUNDLE_CREDENTIALS'], '1')
            self.assertEqual(task, expected)
        with self.assertRaises(ValueError):
            builder.build_request(builder.parser().parse_args(['--format', 'msi']), {}, 'darwin-arm64')

    def test_backend_requires_public_client_configuration(self):
        with self.assertRaises(ValueError): config.validate({})
        config.validate({'NUVIO_SUPABASE_URL': 'https://example.com', 'NUVIO_SUPABASE_ANON_KEY': 'sb_publishable_test'})
        for key in ('sb_secret_test', 'header.' + base64.urlsafe_b64encode(json.dumps({'role': 'service_role'}).encode()).decode().rstrip('=') + '.signature'):
            with self.assertRaises(ValueError):
                config.validate({'NUVIO_SUPABASE_URL': 'https://example.com', 'NUVIO_SUPABASE_ANON_KEY': key})


if __name__ == '__main__': unittest.main()
