import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import vegapunk as v

# What `docker inspect vegapunk` reports for the documented installation.
ROW = {
    'State': {'Status': 'running', 'Health': {'Status': 'healthy'}},
    'HostConfig': {
        'NetworkMode': 'vegapunk_default',
        'PortBindings': {'8000/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '8000'}]},
    },
    'Config': {'Env': ['VEGAPUNK_HOST_ROOT=/host', 'VEGAPUNK_SECURE_COOKIES=1']},
}


def answers(health=None, admin=False):
    replies = {
        '/api/health': {'status': 'ok'} if health is None else health,
        '/api/setup/status': {'admin_created': admin, 'token_required': not admin},
    }
    return lambda path: replies[path]


class VegapunkTests(unittest.TestCase):
    def setUp(self):
        self.c = config.load(ROOT / '.env.example')

    def status(self, row, get=None):
        with (
            patch.object(v, '_inspect', return_value=row),
            patch.object(v, '_get', side_effect=get or answers()),
        ):
            v.status(self.c, ROOT)

    def test_status_accepts_the_documented_installation(self):
        self.status(ROW)
        self.status(ROW, answers(admin=True))

    def test_status_refuses_anything_published_beyond_loopback(self):
        for bindings in (
            # Upstream's default: every interface.
            {'8000/tcp': [{'HostIp': '', 'HostPort': '8000'}]},
            {'8000/tcp': [{'HostIp': '0.0.0.0', 'HostPort': '8000'}]},
            {'8000/tcp': [{'HostIp': '192.168.1.101', 'HostPort': '8000'}]},
            # Loopback plus a second listener, or another port than the route's.
            {
                '8000/tcp': [
                    {'HostIp': '127.0.0.1', 'HostPort': '8000'},
                    {'HostIp': '::', 'HostPort': '8000'},
                ]
            },
            {'8000/tcp': [{'HostIp': '127.0.0.1', 'HostPort': '8080'}]},
            {},
        ):
            row = copy.deepcopy(ROW)
            row['HostConfig']['PortBindings'] = bindings
            with self.assertRaisesRegex(RuntimeError, 'only 127.0.0.1:8000'):
                self.status(row)
        row = copy.deepcopy(ROW)
        row['HostConfig']['NetworkMode'] = 'host'
        with self.assertRaisesRegex(RuntimeError, 'only 127.0.0.1:8000'):
            self.status(row)

    def test_status_requires_health_secure_cookies_and_a_local_answer(self):
        for state in (
            {'Status': 'exited'},
            {'Status': 'running', 'Health': {'Status': 'starting'}},
            {'Status': 'running'},
        ):
            with self.assertRaisesRegex(RuntimeError, 'not running healthy'):
                self.status(dict(ROW, State=state))
        for env in (['VEGAPUNK_HOST_ROOT=/host'], ['VEGAPUNK_SECURE_COOKIES=0'], None):
            with self.assertRaisesRegex(RuntimeError, 'VEGAPUNK_SECURE_COOKIES=1'):
                self.status(dict(ROW, Config={'Env': env}))
        for get in (answers(health={'status': 'starting'}), answers(health=['ok'])):
            with self.assertRaisesRegex(RuntimeError, 'local API is unreachable'):
                self.status(ROW, get)
        with (
            patch.object(v, '_inspect', return_value=ROW),
            patch.object(v, '_get', side_effect=OSError('refused')),
            self.assertRaisesRegex(RuntimeError, 'local API is unreachable'),
        ):
            v.status(self.c, ROOT)

    def test_a_missing_container_is_reported_plainly(self):
        with (
            patch.object(v.runtime, 'docker_prefix', return_value=['docker']),
            patch.object(v.runtime, 'run', side_effect=RuntimeError('docker: command failed')),
            self.assertRaisesRegex(RuntimeError, 'No container named vegapunk'),
        ):
            v.status(self.c, ROOT)

    def test_homepage_card_is_a_plain_link_added_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'homepage').mkdir()
            live = root / 'homepage/services.yaml'
            live.write_text(
                '- Utility:\n    - ntfy:\n        href: https://ntfy.xdadwal.in\n        widget:\n          type: customapi\n'
                '- Personal:\n    - HealthLog:\n        href: https://health.xdadwal.in\n'
            )
            c = dict(self.c, DATA_ROOT=d)
            v.homepage(c, root)
            import yaml

            data = yaml.safe_load(live.read_text())
            self.assertEqual(
                data[0]['Utility'],
                [
                    {'ntfy': {'href': 'https://ntfy.xdadwal.in', 'widget': {'type': 'customapi'}}},
                    {
                        'Vegapunk': {
                            'icon': 'mdi-server',
                            'href': 'https://vegapunk.xdadwal.in',
                            'description': 'Server and containers (local network)',
                        }
                    },
                ],
            )
            self.assertEqual(
                data[1], {'Personal': [{'HealthLog': {'href': 'https://health.xdadwal.in'}}]}
            )
            self.assertEqual(len(list((root / 'local/vegapunk-backups').iterdir())), 1)
            text = live.read_text()
            v.homepage(c, root)
            self.assertEqual(live.read_text(), text)
            self.assertEqual(len(list((root / 'local/vegapunk-backups').iterdir())), 1)

    def test_seed_card_matches_the_merged_one(self):
        import yaml

        seed = yaml.safe_load((ROOT / 'configs/homepage/services.yaml').read_text())
        cards = v.homepage_services.cards(seed, 'Vegapunk')
        self.assertEqual(
            cards,
            [
                {
                    'icon': 'mdi-server',
                    'href': 'https://vegapunk.{{HOMEPAGE_VAR_DOMAIN}}',
                    'description': 'Server and containers (local network)',
                }
            ],
        )

    def test_dns_uses_the_exact_lan_name(self):
        with patch.object(v.adguard, 'ensure_rewrite') as ensure:
            v.dns(self.c, ROOT)
        self.assertEqual(ensure.call_args.args[2], 'vegapunk.xdadwal.in')

    def test_lan_route_guards_before_proxying(self):
        lan = (ROOT / 'configs/nginx/deployed/ohara-lan.conf').read_text()
        blocks = [b for b in lan.split('\nserver {') if 'server_name vegapunk.xdadwal.in;' in b]
        self.assertEqual(len(blocks), 1)
        block = blocks[0]
        guard = 'if ($ohara_lan_allowed = 0) { return 403; }'
        self.assertLess(block.index(guard), block.index('proxy_pass http://127.0.0.1:8000;'))
        for line in (
            'access_log off;',
            'proxy_read_timeout 300s;',
            'proxy_buffering off;',
            'proxy_set_header X-Forwarded-For $remote_addr;',
        ):
            self.assertIn(line, block)
        redirect = lan.split('\nserver {')[1]
        self.assertIn('vegapunk.xdadwal.in', redirect)
        self.assertLess(redirect.index(guard), redirect.index('return 301'))
        # It holds the Docker socket: no public template or baseline may route to it.
        for public in (
            'configs/nginx/https.template',
            'configs/nginx/http.template',
            'configs/nginx/deployed/ohara.conf',
        ):
            text = (ROOT / public).read_text()
            self.assertNotIn('vegapunk', text)
            self.assertNotIn('127.0.0.1:8000', text)


if __name__ == '__main__':
    unittest.main()
