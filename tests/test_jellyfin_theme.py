import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import jellyfin_theme as theme


class ThemeTests(unittest.TestCase):
    def test_client_uses_jellyfin_authorization_header(self):
        class API:
            def __init__(self):
                self.headers = {}

            def call(self, path):
                self.path = path
                return []

        api = API()
        with (
            patch.object(
                theme.credentials,
                'read',
                return_value={'HOMEPAGE_VAR_JELLYFIN_API_KEY': 'fixture-api-token'},
            ),
            patch.object(theme.media, 'Client', return_value=api),
        ):
            self.assertIs(theme.client(ROOT), api)
        self.assertIn('Token="fixture-api-token"', api.headers['Authorization'])
        self.assertNotIn('X-Emby-Token', api.headers)
        self.assertEqual(api.path, '/Users')

    def test_css_keeps_existing_branding_and_install_is_idempotent(self):
        original = '.pageTitle { background-image: url(/my-logo.png); }'
        result = theme.css(original)
        self.assertIn(original, result)
        self.assertEqual(theme.css(result), result)
        self.assertEqual(theme.css(result, remove=True), original)

    def test_index_preserves_application_scripts_and_injects_once(self):
        original = '<html><body><script src="main.js"></script></body></html>'
        result = theme.inject(original)
        self.assertIn('<script src="main.js"></script>', result)
        self.assertEqual(result.count('data-abyss-spotlight'), 1)
        self.assertEqual(theme.inject(result), result)
        with self.assertRaises(ValueError):
            theme.inject('not a web index')

    def test_still_watching_default_is_one_optional_marked_script(self):
        original = '<html><body><script src="main.js"></script></body></html>'
        plain = theme.inject(original)
        self.assertNotIn('ohara', plain)
        result = theme.inject(original, 'long')
        self.assertEqual(result.count('data-abyss-spotlight'), 1)
        self.assertEqual(result.count('data-ohara-still-watching="long"'), 1)
        self.assertIn('src="ui/' + theme.DEFAULTS + '"', result)
        self.assertEqual(theme.inject(result, 'long'), result)
        self.assertEqual(theme.inject(result, 'short').count('data-ohara-still-watching'), 1)
        self.assertEqual(theme.inject(result), plain)
        with self.assertRaises(ValueError):
            theme.inject(original, 'long"></script><script>alert(1)')
        script = (ROOT / theme.DEFAULTS_SOURCE).read_text()
        for preset in config.STILL_WATCHING:
            self.assertIn("'" + preset + "'", script)
        self.assertIn('=== null', script)  # never overwrite a saved choice

    def test_still_watching_setting_is_validated(self):
        text = (ROOT / '.env.example').read_text()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / '.env'
            path.write_text(text)
            self.assertNotIn('JELLYFIN_STILL_WATCHING', config.load(path))
            for value in config.STILL_WATCHING:
                path.write_text(text + '\nJELLYFIN_STILL_WATCHING=' + value + '\n')
                self.assertEqual(config.load(path)['JELLYFIN_STILL_WATCHING'], value)
            for value in ['disabled', 'Long', 'verylong', '5']:
                path.write_text(text + '\nJELLYFIN_STILL_WATCHING=' + value + '\n')
                with self.subTest(value=value), self.assertRaises(ValueError):
                    config.load(path)

    def test_overlay_follows_the_still_watching_setting(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'jellyfin-theme'
            (base / 'ui').mkdir(parents=True)
            c = {'DATA_ROOT': directory}
            wanted = dict(c, JELLYFIN_STILL_WATCHING='long')
            self.assertEqual(theme.files(c), theme.FILES)
            self.assertEqual(theme.files(wanted), theme.FILES + (theme.DEFAULTS,))

            def install(config_values, preset=None):
                names = ['index.html'] + ['ui/' + name for name in theme.files(config_values)]
                for name in names:
                    (base / name).write_bytes(b'fixture')
                manifest = {
                    'schema': 1,
                    'enabled': True,
                    'image': config.images(ROOT / 'versions/stack.env')['JELLYFIN_IMAGE'],
                    'files': {name: hashlib.sha256(b'fixture').hexdigest() for name in names},
                }
                if preset:
                    manifest['still_watching'] = preset
                (base / 'manifest.json').write_text(json.dumps(manifest))

            override = ['-f', str(ROOT / 'compose/overrides/jellyfin-theme.yaml')]
            # An overlay built before the setting existed keeps working without it.
            install(c)
            self.assertEqual(theme.override(c, ROOT), override)
            # Setting, changing or removing it needs a rebuild before the next start.
            with self.assertRaisesRegex(ValueError, 'jellyfin-theme refresh'):
                theme.override(wanted, ROOT)
            install(wanted, 'long')
            self.assertEqual(theme.override(wanted, ROOT), override)
            with self.assertRaisesRegex(ValueError, 'jellyfin-theme refresh'):
                theme.override(dict(c, JELLYFIN_STILL_WATCHING='short'), ROOT)
            with self.assertRaisesRegex(ValueError, 'jellyfin-theme refresh'):
                theme.override(c, ROOT)

    def test_refresh_recreates_only_an_enabled_overlay_and_skips_branding(self):
        for enabled in (True, False):
            with (
                self.subTest(enabled=enabled),
                patch.object(theme, 'prepare', return_value={'enabled': enabled}) as prepare,
                patch.object(theme, '_recreate') as recreate,
                patch.object(theme, 'apply') as apply,
                patch.object(theme, 'client') as client,
            ):
                theme.refresh({'DATA_ROOT': '/unused'}, ROOT)
                prepare.assert_called_once_with({'DATA_ROOT': '/unused'}, ROOT)
                self.assertEqual(recreate.call_count, 1 if enabled else 0)
                apply.assert_not_called()
                client.assert_not_called()

    def test_enabled_overlay_rejects_image_drift_and_changed_files(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory) / 'jellyfin-theme'
            (base / 'ui').mkdir(parents=True)
            names = ['index.html'] + ['ui/' + name for name in theme.FILES]
            for name in names:
                (base / name).write_bytes(b'fixture')
            manifest = {
                'schema': 1,
                'enabled': True,
                'image': config.images(ROOT / 'versions/stack.env')['JELLYFIN_IMAGE'],
                'files': {name: hashlib.sha256(b'fixture').hexdigest() for name in names},
            }
            (base / 'manifest.json').write_text(json.dumps(manifest))
            c = {'DATA_ROOT': directory}
            self.assertEqual(
                theme.override(c, ROOT), ['-f', str(ROOT / 'compose/overrides/jellyfin-theme.yaml')]
            )
            (base / 'index.html').write_bytes(b'operator edit')
            with self.assertRaisesRegex(ValueError, 'changed or are missing'):
                theme.override(c, ROOT)
            manifest['image'] = 'different-image'
            (base / 'manifest.json').write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'image changed'):
                theme.override(c, ROOT)

    def test_display_changes_preserve_home_order_and_private_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            user_id = 'a' * 32
            old_branding = {
                'CustomCss': '.my-logo { color: red; }',
                'LoginDisclaimer': 'Keep this',
                'SplashscreenEnabled': False,
            }
            old_prefs = {
                'Id': 'settings',
                'CustomPrefs': {
                    'homesection0': 'smalllibrarytiles',
                    'appTheme': 'blue',
                    'extra': 'keep',
                },
            }
            writes = {}

            class API:
                def call(self, path, body=None):
                    if body is not None:
                        writes[path] = body
                        return
                    if path == '/Branding/Configuration':
                        return copy.deepcopy(old_branding)
                    if path == '/Users':
                        return [{'Id': user_id}]
                    return copy.deepcopy(old_prefs)

            backup = theme.apply(API(), root)
            branding = writes['/System/Configuration/Branding']
            self.assertEqual(branding['LoginDisclaimer'], 'Keep this')
            self.assertFalse(branding['SplashscreenEnabled'])
            self.assertIn(old_branding['CustomCss'], branding['CustomCss'])
            prefs = next(v for k, v in writes.items() if k.startswith('/DisplayPreferences'))[
                'CustomPrefs'
            ]
            self.assertEqual(
                prefs,
                {
                    'homesection0': 'smalllibrarytiles',
                    'appTheme': 'dark',
                    'dashboardTheme': 'dark',
                    'extra': 'keep',
                },
            )
            self.assertEqual(json.loads((backup / 'branding.json').read_text()), old_branding)
            self.assertEqual((backup / 'branding.json').stat().st_mode & 0o777, 0o600)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o700)

    def test_api_failure_restores_branding_even_if_preference_restore_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            branding = {'CustomCss': 'original logo CSS', 'LoginDisclaimer': 'keep'}
            brand_writes = []

            class API:
                def call(self, path, body=None):
                    if body is not None:
                        if path.startswith('/DisplayPreferences'):
                            raise RuntimeError('fixture failure')
                        brand_writes.append(copy.deepcopy(body))
                        return
                    if path == '/Branding/Configuration':
                        return copy.deepcopy(branding)
                    if path == '/Users':
                        return [{'Id': 'b' * 32}]
                    return {'CustomPrefs': {'homesection0': 'keep'}}

            with self.assertRaisesRegex(RuntimeError, 'rollback incomplete'):
                theme.apply(API(), Path(directory))
            self.assertEqual(brand_writes[-1], branding)


if __name__ == '__main__':
    unittest.main()
