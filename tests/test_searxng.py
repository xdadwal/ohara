import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

from deployment_fixtures import copy_deployment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import credential_fixtures
import credentials
import runtime
import searxng


class SearxngTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        (self.root / '.env').write_text((ROOT / '.env.example').read_text())
        credential_fixtures.write(self.root)
        self.c = config.load(ROOT / '.env.example')

    def drop_secret(self):
        path = self.root / '.env'
        path.write_text(
            ''.join(
                line
                for line in path.read_text().splitlines(keepends=True)
                if not line.startswith('SEARXNG_SECRET=')
            )
        )

    def model(self):
        return json.loads(
            runtime.compose(
                self.c, ROOT, ['config', '--format', 'json'], capture=True, docker=['docker']
            )
        )

    def test_settings(self):
        settings = yaml.safe_load((ROOT / 'configs/searxng/settings.yml').read_text())
        self.assertIs(settings['use_default_settings'], True)
        self.assertEqual(settings['search'], {'safe_search': 1, 'formats': ['html', 'json']})
        self.assertEqual(settings['server'], {'limiter': False})  # no secret_key in Git
        self.assertNotIn('engines', settings)

    def test_container_is_private_unprivileged_and_on_its_own_network(self):
        model = self.model()
        service = model['services']['searxng']
        (port,) = service['ports']
        self.assertEqual(
            (port['host_ip'], port['published'], port['target']), ('127.0.0.1', '8082', 8080)
        )
        self.assertEqual(set(service['networks']), {'searxng'})
        self.assertEqual(model['networks']['searxng']['name'], 'searxng')
        self.assertEqual(service['user'], '977:977')
        self.assertEqual(
            service['environment']['SEARXNG_CONTACT_URL'], 'https://' + self.c['DOMAIN']
        )
        self.assertEqual(service['cap_drop'], ['ALL'])
        (mount,) = service['volumes']
        self.assertEqual(mount['source'], str(ROOT / 'configs/searxng'))
        self.assertTrue(mount['read_only'])

    def test_exposure_is_rejected_and_networks_are_not_restricted(self):
        model = self.model()
        model['services']['searxng']['ports'] = [
            {'host_ip': '0.0.0.0', 'published': '8082', 'target': 8080}
        ]
        with self.assertRaisesRegex(ValueError, 'unexpected port exposure'):
            runtime.validate_model(model, self.c)
        # Owner decision, 2026-12-13: who may reach it is Nginx's rule, not Docker's.
        for name, network in [('radarr', 'searxng'), ('searxng', 'default')]:
            model = self.model()
            model['services'][name]['networks'][network] = None
            runtime.validate_model(model, self.c)

    def test_secret_reaches_compose_only_from_the_private_file(self):
        copy_deployment(self.root, 'versions/stack.env')
        secret = credentials.searxng_environment(self.root)['SEARXNG_SECRET']
        with (
            patch.dict(os.environ, {'SEARXNG_SECRET': 'ambient-value'}),
            patch.object(runtime, 'run') as run,
        ):
            runtime.compose(self.c, self.root, ['up', '-d'], docker=['sudo', '-n', 'docker'])
            self.assertEqual(run.call_args.kwargs['env']['SEARXNG_SECRET'], secret)
            preserved = run.call_args.args[0][2]
            self.assertIn('SEARXNG_SECRET', preserved)
            self.assertNotIn(secret, ' '.join(run.call_args.args[0]))
            runtime.compose(self.c, self.root, ['config'], docker=['docker'])
            self.assertNotIn('SEARXNG_SECRET', run.call_args.kwargs['env'])

    def test_missing_secret_stops_a_full_start_but_not_the_boot_time_media_start(self):
        runtime.require_full_stack_inputs(self.root)
        self.drop_secret()
        with self.assertRaisesRegex(ValueError, 'SEARXNG_SECRET'):
            runtime.require_full_stack_inputs(self.root)
        credentials.load(self.root)  # scripts/media-pool start and stop depend on this
        self.assertEqual(credentials.searxng_environment(self.root), {})

    def test_short_secret_is_rejected_without_echoing_it(self):
        self.drop_secret()
        with (self.root / '.env').open('a') as stream:
            stream.write('SEARXNG_SECRET=too-short\n')
        with self.assertRaisesRegex(ValueError, 'at least 32') as caught:
            credentials.searxng_environment(self.root)
        self.assertNotIn('too-short', str(caught.exception))

    def test_dns_uses_the_exact_lan_name(self):
        with (
            patch.object(searxng.adguard, 'ensure_rewrite') as ensure,
            patch('sys.stdout', new=io.StringIO()),
        ):
            searxng.dns(self.c, ROOT)
        self.assertEqual(ensure.call_args.args[2], 'searxng.xdadwal.in')

    def test_route_guards_before_proxying_and_is_never_public(self):
        deployed = ROOT / 'configs/nginx/deployed'
        text = (deployed / 'ohara-lan.conf').read_text()
        blocks = text.split('\nserver {')
        guard = 'if ($ohara_search_allowed = 0) { return 403; }'
        redirect, block = [b for b in blocks if 'server_name searxng.xdadwal.in;' in b]
        self.assertLess(block.index(guard), block.index('proxy_pass http://127.0.0.1:8082;'))
        self.assertIn('access_log off;', block)
        self.assertIn('listen 80;', redirect)
        self.assertLess(redirect.index(guard), redirect.index('return 301'))
        # No other route accepts container addresses, and the shared port-80 block
        # does not answer for this name.
        self.assertEqual(text.count(guard), 2)
        self.assertNotIn('searxng', blocks[1])
        public = [p for p in deployed.glob('*.conf') if p.name != 'ohara-lan.conf']
        for path in public + list((ROOT / 'configs/nginx').glob('*.template')):
            text = path.read_text()
            self.assertNotIn('8082', text, path.name)
            self.assertNotIn('searxng', text, path.name)

    def test_only_the_search_allowlist_adds_container_addresses(self):
        text = (ROOT / 'configs/nginx/deployed/ohara-lan.conf').read_text()
        lan, search = [
            set(re.findall(r'^\s+(\S+) 1;$', body, re.M))
            for body in re.findall(r'^geo \$ohara_\w+_allowed \{\n(.*?)^\}', text, re.M | re.S)
        ]
        self.assertEqual(lan, {'127.0.0.1/32', '::1/128', '192.168.1.0/24'})
        self.assertEqual(search, lan | {'172.16.0.0/12'})
        for body in re.findall(r'^geo .*?^\}', text, re.M | re.S):
            self.assertIn('default 0;', body)


if __name__ == '__main__':
    unittest.main()
