import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import credential_fixtures
import credentials
import healthlog as h

FIXTURE = {
    'HEALTHLOG_DB_PASSWORD': 'fixtureDatabasePassword01',
    'HEALTHLOG_ENCRYPTION_KEY': 'a1' * 32,
    'HEALTHLOG_API_TOKEN_HMAC_KEY': 'b2' * 32,
}


def private_env(directory, values):
    path = Path(directory) / '.env'
    path.write_text(''.join(f'{k}={v}\n' for k, v in values.items()))
    path.chmod(0o600)
    return Path(directory)


class HealthLogTests(unittest.TestCase):
    def setUp(self):
        self.c = config.load(ROOT / '.env.example')

    def model(self, c=None):
        with patch.object(h, 'secrets', return_value=dict(FIXTURE)):
            return json.loads(
                h.compose(c or self.c, ROOT, ['config', '--format', 'json'], capture=True)
            )

    def test_compose_receives_only_its_own_values(self):
        with (
            patch.dict(os.environ, {'COMPOSE_FILE': '/wrong', 'RADARR_API_KEY': 'ambient-secret'}),
            patch.object(h.runtime, 'docker_prefix', return_value=['docker']),
            patch.object(h.runtime, 'run') as run,
            patch.object(h, 'secrets', return_value=dict(FIXTURE)),
        ):
            h.compose(self.c, ROOT, ['up', '-d'])
            env = run.call_args.kwargs['env']
            self.assertEqual(set(env) & credentials.ALL_KEYS, credentials.HEALTHLOG_KEYS)
            self.assertNotIn('COMPOSE_FILE', env)
            self.assertIn(str(ROOT / 'compose/healthlog.yaml'), run.call_args.args[0])
            # Inspecting or stopping containers never needs the real secrets.
            h.compose(self.c, ROOT, ['ps'], static=True)
            env = run.call_args.kwargs['env']
            self.assertEqual({env[k] for k in credentials.HEALTHLOG_KEYS}, {''})

    def test_static_check_and_reviewed_model(self):
        h.check(self.c, ROOT, static=True)
        model = self.model()
        h.validate_model(model, self.c, ROOT, FIXTURE)
        app, db = model['services']['app'], model['services']['db']
        self.assertEqual(app['environment']['APP_URL'], 'https://health.xdadwal.in')
        self.assertEqual(app['environment']['NEXT_PUBLIC_APP_URL'], 'https://health.xdadwal.in')
        for flag in (
            'UPDATE_CHECK_DISABLED',
            'PASSWORD_BREACH_CHECK_DISABLED',
            'IP_GEO_LOOKUP_DISABLED',
        ):
            self.assertEqual(app['environment'][flag], '1')
        self.assertEqual(
            app['environment']['NOTIFICATION_PRIVATE_ORIGINS'], 'https://ntfy.xdadwal.in'
        )
        self.assertEqual(app['environment']['ADMIN_AI_BASE_URL_ALLOWLIST'], '')
        self.assertNotIn('ports', db)
        self.assertNotIn('/var/run/docker.sock', json.dumps(model))
        self.assertEqual(set(model['services']), {'app', 'db'})

    def test_model_changes_that_widen_exposure_are_refused(self):
        def broken(change):
            model = self.model()
            change(model)
            with self.assertRaises(ValueError):
                h.validate_model(model, self.c, ROOT, FIXTURE)

        broken(lambda m: m['services']['app']['ports'][0].update(host_ip='0.0.0.0'))
        broken(lambda m: m['services']['db'].update(ports=[{'published': '5432', 'target': 5432}]))
        broken(lambda m: m['services']['app']['environment'].pop('UPDATE_CHECK_DISABLED'))
        broken(lambda m: m['services']['app']['environment'].update(IP_GEO_LOOKUP_DISABLED=''))
        broken(lambda m: m['services']['app']['environment'].update(OIDC_ISSUER_URL='https://x'))
        broken(
            lambda m: m['services']['app']['environment'].update(
                NOTIFICATION_PRIVATE_ORIGINS='https://ntfy.xdadwal.in,http://192.168.1.1'
            )
        )
        broken(
            lambda m: m['services']['app']['environment'].update(
                ADMIN_AI_BASE_URL_ALLOWLIST='api.example.com'
            )
        )
        broken(lambda m: m['services']['app'].update(image='ghcr.io/mbombeck/healthlog:latest'))
        broken(lambda m: m['services']['app'].update(cap_drop=[]))
        broken(lambda m: m['services']['app'].update(privileged=True))
        broken(lambda m: m['services']['db'].update(network_mode='host'))
        broken(lambda m: m['services']['app']['volumes'][0].update(source='/ohara/mnt/healthlog'))
        broken(lambda m: m['networks']['default'].update(external=True, name='ohara_default'))
        broken(lambda m: m['services'].update(extra={'image': 'x'}))

    def test_ai_hosts_are_empty_unless_the_owner_lists_them(self):
        def load(line):
            with tempfile.TemporaryDirectory() as d:
                env = Path(d) / '.env'
                env.write_text((ROOT / '.env.example').read_text() + line)
                return config.load(env)

        self.assertNotIn('HEALTHLOG_AI_HOSTS', self.c)
        self.assertEqual(h.ai_hosts(self.c), '')
        listed = load('HEALTHLOG_AI_HOSTS=api.example.com,llm.example.org\n')
        self.assertEqual(h.ai_hosts(listed), 'api.example.com,llm.example.org')
        model = self.model(listed)
        self.assertEqual(
            model['services']['app']['environment']['ADMIN_AI_BASE_URL_ALLOWLIST'],
            'api.example.com,llm.example.org',
        )
        h.validate_model(model, listed, ROOT, FIXTURE)
        # A project that allows a host the configuration does not list is refused.
        with self.assertRaises(ValueError):
            h.validate_model(model, self.c, ROOT, FIXTURE)
        for bad in (
            'https://api.example.com',
            'api.example.com/v1',
            'api.example.com:8443',
            '192.168.1.5',
            'localhost',
            '*.example.com',
            'API.example.com',
            'api.example.com,',
            'api.example.com,api.example.com',
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                load(f'HEALTHLOG_AI_HOSTS={bad}\n')

    def test_pins_require_the_official_release_and_matching_database(self):
        pins = h.images(ROOT)
        self.assertRegex(pins['HEALTHLOG_IMAGE'], r'^ghcr\.io/mbombeck/healthlog:v[0-9.]+@sha256:')
        self.assertRegex(pins['HEALTHLOG_POSTGRES_IMAGE'], r'^postgres:18\.[0-9]+-alpine@sha256:')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'versions').mkdir()
            for bad in (
                'ghcr.io/mbombeck/healthlog:latest@sha256:' + 'a' * 64,
                'ghcr.io/mbombeck/healthlog:v1.49.1',
                'example.org/healthlog:v1.49.1@sha256:' + 'a' * 64,
            ):
                (root / 'versions/healthlog.env').write_text(
                    f'HEALTHLOG_IMAGE={bad}\n'
                    f'HEALTHLOG_POSTGRES_IMAGE={pins["HEALTHLOG_POSTGRES_IMAGE"]}\n'
                )
                with self.assertRaises(ValueError):
                    h.images(root)

    def test_secrets_are_validated_and_never_generated(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(h.secrets(private_env(d, FIXTURE)), FIXTURE)
        cases = {
            'missing key': {k: v for k, v in FIXTURE.items() if k != 'HEALTHLOG_ENCRYPTION_KEY'},
            'short password': FIXTURE | {'HEALTHLOG_DB_PASSWORD': 'short'},
            'password needing URL escaping': FIXTURE
            | {'HEALTHLOG_DB_PASSWORD': 'p@ss/word:with#chars'},
            'key that is not 64 hex': FIXTURE | {'HEALTHLOG_ENCRYPTION_KEY': 'z' * 64},
            'short HMAC key': FIXTURE | {'HEALTHLOG_API_TOKEN_HMAC_KEY': 'ab' * 16},
            'reused value': FIXTURE
            | {'HEALTHLOG_API_TOKEN_HMAC_KEY': FIXTURE['HEALTHLOG_ENCRYPTION_KEY']},
        }
        for label, values in cases.items():
            with (
                self.subTest(label),
                tempfile.TemporaryDirectory() as d,
                self.assertRaises(ValueError),
            ):
                h.secrets(private_env(d, values))
        # The main configuration accepts the keys without returning their values.
        with tempfile.TemporaryDirectory() as d:
            env = Path(d) / '.env'
            env.write_text(
                (ROOT / '.env.example').read_text()
                + ''.join(f'{k}={v}\n' for k, v in FIXTURE.items())
            )
            self.assertFalse(set(config.load(env)) & credentials.HEALTHLOG_KEYS)

    def test_every_env_reader_accepts_the_keys_filled_or_empty(self):
        # The owner may add the three names first and the values later. Neither
        # state may stop the main stack or another project from reading .env.
        for values in (FIXTURE, dict.fromkeys(FIXTURE, '')):
            with self.subTest(filled=bool(values['HEALTHLOG_DB_PASSWORD'])):
                with tempfile.TemporaryDirectory() as d:
                    root = Path(d)
                    (root / '.env').write_text((ROOT / '.env.example').read_text())
                    credential_fixtures.write(root)
                    with (root / '.env').open('a') as stream:
                        stream.write(''.join(f'{k}={v}\n' for k, v in values.items()))
                    c = config.load(root / '.env')
                    homepage, media = credentials.load(root)
                    exposed = set(c) | set(homepage) | set(media)
                    self.assertFalse(exposed & credentials.HEALTHLOG_KEYS)
                    credentials.admin_widget_environment(root, media)
                    credentials.read_env(root, {'RADARR_API_KEY'})
                    if values is FIXTURE:
                        self.assertEqual(h.secrets(root), FIXTURE)
                    else:
                        with self.assertRaises(ValueError):
                            h.secrets(root)

    def test_storage_stays_off_the_media_pool_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            c = dict(self.c, DATA_ROOT=d, MEDIA_ROOT=d + '/media')
            self.assertEqual(h.storage(c), Path(d) / 'healthlog')
            with self.assertRaises(ValueError):
                h.storage(dict(c, MEDIA_ROOT=d))
            with self.assertRaises(ValueError):
                h.storage(dict(c, MEDIA_ROOT=d + '/healthlog'))
            (Path(d) / 'elsewhere').mkdir()
            (Path(d) / 'healthlog').symlink_to(Path(d) / 'elsewhere', target_is_directory=True)
            with self.assertRaises(ValueError):
                h.storage(c)

    def test_prepare_needs_root_for_new_directories_and_never_reowns(self):
        with tempfile.TemporaryDirectory() as d:
            c = dict(
                self.c,
                DATA_ROOT=d,
                MEDIA_ROOT=d + '/media',
                RUN_UID=str(os.getuid()),
                RUN_GID=str(os.getgid()),
            )
            with patch.object(h.os, 'geteuid', return_value=1000), self.assertRaises(RuntimeError):
                h.prepare(c, ROOT)
            self.assertFalse((Path(d) / 'healthlog').exists())
            # Existing directories with the wrong owner are reported, not changed.
            base = Path(d) / 'healthlog'
            for name in ('backups', 'postgres'):
                (base / name).mkdir(parents=True)
            (base / 'postgres/keep').write_text('keep')
            before = (base / 'backups').stat()
            with patch.object(h.os, 'geteuid', return_value=1000), self.assertRaises(ValueError):
                h.prepare(c, ROOT)
            self.assertEqual((base / 'postgres/keep').read_text(), 'keep')
            self.assertEqual((base / 'backups').stat().st_uid, before.st_uid)
            # With the owners the images need, the same layout is accepted.
            owners = {base / 'backups': h.APP_OWNER, base / 'postgres': h.DATABASE_OWNER}

            def filesystem(kind):
                return json.dumps({'filesystems': [{'target': '/', 'fstype': kind}]})

            def space(gib):
                return patch.object(
                    h.shutil, 'disk_usage', return_value=type('U', (), {'free': gib * 2**30})()
                )

            with patch.object(h, '_owner', side_effect=lambda path: owners[path]), space(100):
                with patch.object(h.runtime, 'run', return_value=filesystem('ext4')):
                    self.assertEqual(h.require_storage(c), 100)
                    with space(h.MINIMUM_FREE_GIB - 1), self.assertRaises(ValueError):
                        h.require_storage(c)
                # The database never goes on the pool, a network share or memory.
                for kind in ('fuse.mergerfs', 'nfs4', 'tmpfs'):
                    with (
                        patch.object(h.runtime, 'run', return_value=filesystem(kind)),
                        self.assertRaises(ValueError),
                    ):
                        h.require_storage(c)

    def test_status_requires_both_containers_healthy(self):
        rows = [
            {'Service': 'app', 'State': 'running', 'Health': 'healthy'},
            {'Service': 'db', 'State': 'running', 'Health': 'healthy'},
        ]
        with (
            patch.object(h, 'compose', return_value='\n'.join(json.dumps(r) for r in rows)),
            patch.object(h, '_get', return_value={'data': {'version': '1.49.1'}}),
        ):
            h.status(self.c, ROOT)
        for bad in ([rows[0]], [rows[0], dict(rows[1], Health='starting')], []):
            with (
                patch.object(h, 'compose', return_value=json.dumps(bad)),
                self.assertRaises(RuntimeError),
            ):
                h.status(self.c, ROOT)

    def test_homepage_card_is_a_plain_link_added_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'homepage').mkdir()
            live = root / 'homepage/services.yaml'
            live.write_text(
                '- Utility:\n    - ntfy:\n        href: https://ntfy.xdadwal.in\n        widget:\n          type: customapi\n'
            )
            c = dict(self.c, DATA_ROOT=d)
            h.homepage(c, root)
            import yaml

            data = yaml.safe_load(live.read_text())
            self.assertEqual(
                data[0]['Utility'],
                [{'ntfy': {'href': 'https://ntfy.xdadwal.in', 'widget': {'type': 'customapi'}}}],
            )
            self.assertEqual(list(data[1]), ['Personal'])
            self.assertEqual(
                data[1]['Personal'][0]['HealthLog'],
                {
                    'icon': 'mdi-heart-pulse',
                    'href': 'https://health.xdadwal.in',
                    'description': 'Family health record (local network)',
                },
            )
            self.assertEqual(len(list((root / 'local/healthlog-backups').iterdir())), 1)
            text = live.read_text()
            h.homepage(c, root)
            self.assertEqual(live.read_text(), text)

    def test_dns_uses_the_exact_lan_name(self):
        with patch.object(h.adguard, 'ensure_rewrite') as ensure:
            h.dns(self.c, ROOT)
        self.assertEqual(ensure.call_args.args[2], 'health.xdadwal.in')

    def test_lan_route_guards_before_proxying_and_allows_large_imports(self):
        lan = (ROOT / 'configs/nginx/deployed/ohara-lan.conf').read_text()
        blocks = [b for b in lan.split('\nserver {') if 'server_name health.xdadwal.in;' in b]
        self.assertEqual(len(blocks), 1)
        block = blocks[0]
        guard = 'if ($ohara_lan_allowed = 0) { return 403; }'
        self.assertLess(block.index(guard), block.index('proxy_pass http://127.0.0.1:3020;'))
        for line in (
            'access_log off;',
            'client_max_body_size 1600m;',
            'proxy_read_timeout 300s;',
            'proxy_buffering off;',
            'proxy_set_header X-Forwarded-For $remote_addr;',
        ):
            self.assertIn(line, block)
        redirect = lan.split('\nserver {')[1]
        self.assertIn('health.xdadwal.in', redirect)
        self.assertLess(redirect.index(guard), redirect.index('return 301'))
        # The generic public template must never gain this private service.
        self.assertNotIn('3020', (ROOT / 'configs/nginx/https.template').read_text())
        self.assertNotIn('health.', (ROOT / 'configs/nginx/deployed/ohara.conf').read_text())


if __name__ == '__main__':
    unittest.main()
