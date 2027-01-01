import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import chesskit as k
import config
import credentials


class ChesskitTests(unittest.TestCase):
    def test_compose_sees_only_pins_and_stays_read_only_on_loopback(self):
        with (
            patch.dict(os.environ, {'COMPOSE_FILE': '/wrong', 'RADARR_API_KEY': 'ambient-secret'}),
            patch.object(k.runtime, 'docker_prefix', return_value=['docker']),
            patch.object(k.runtime, 'run') as run,
        ):
            k.compose(ROOT, ['up', '-d'])
            env = run.call_args.kwargs['env']
            self.assertFalse(set(env) & credentials.ALL_KEYS)
            self.assertNotIn('COMPOSE_FILE', env)
            self.assertLessEqual(k.KEYS, set(env))
        k.check(ROOT)

    def test_pins_reject_moving_references(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'versions').mkdir()
            text = (ROOT / 'versions/chesskit.env').read_text()
            for old, new in [
                (
                    'CHESSKIT_COMMIT=9622d502ab9fc84fc1486e22310a7df229a37e93',
                    'CHESSKIT_COMMIT=main',
                ),
                ('1.30.6-alpine@sha256:', '1.30.6-alpine@'),
                ('node:22.24.0-slim@', 'node:latest@'),
            ]:
                self.assertIn(old, text)
                (root / 'versions/chesskit.env').write_text(text.replace(old, new))
                with self.assertRaises(ValueError):
                    k.pins(root)

    def test_build_keeps_telemetry_off_and_headers_on(self):
        dockerfile = (ROOT / 'configs/chesskit/Dockerfile').read_text()
        for key in ('RUN --network=none NEXT_TELEMETRY_DISABLED=1 npm run build', 'npm ci'):
            self.assertIn(key, dockerfile)
        site = (ROOT / 'configs/chesskit/nginx.conf').read_text()
        self.assertEqual(site.count('"require-corp" always'), 3)
        self.assertEqual(site.count('"same-origin" always'), 3)
        self.assertIn('listen 8080;', site)

    def test_route_renders_for_the_host_and_requires_root(self):
        c = config.load(ROOT / '.env.example')
        text = k.render(c, ROOT)
        self.assertTrue(text.startswith(k.MARKER))
        self.assertNotIn('${', text)
        self.assertEqual(text.count('server_name chess.' + c['DOMAIN'] + ';'), 2)
        self.assertIn('proxy_pass http://127.0.0.1:8090;', text)
        self.assertIn(k.CERTIFICATE, text)
        with patch.object(k.os, 'geteuid', return_value=1000), self.assertRaises(ValueError):
            k.proxy(c, ROOT)

    def test_deployed_copy_matches_the_rendered_route(self):
        c = config.load(ROOT / '.env.example')
        c['DOMAIN'] = 'xdadwal.in'
        deployed = ROOT / 'configs/nginx/deployed/ohara-chesskit.conf'
        self.assertEqual(deployed.read_text(), k.render(c, ROOT))

    def test_homepage_adds_one_card_and_preserves_the_rest(self):
        with tempfile.TemporaryDirectory() as d:
            c = config.load(ROOT / '.env.example')
            c['DATA_ROOT'] = d
            (Path(d) / 'homepage').mkdir()
            services = Path(d) / 'homepage/services.yaml'
            seed = yaml.safe_load((ROOT / 'configs/homepage/services.yaml').read_text())
            for group in seed:
                for rows in group.values():
                    rows[:] = [r for r in rows if 'Chesskit' not in r]
            services.write_text(yaml.safe_dump(seed, sort_keys=False))
            root = Path(d) / 'repo'
            root.mkdir()
            k.homepage(c, root)
            data = yaml.safe_load(services.read_text())
            cards = [g['Personal'] for g in data if 'Personal' in g][0]
            self.assertEqual([list(r)[0] for r in cards], ['HealthLog', 'Chesskit'])
            self.assertEqual(cards[1]['Chesskit']['href'], 'https://chess.' + c['DOMAIN'])
            before = services.read_text()
            k.homepage(c, root)
            self.assertEqual(services.read_text(), before)
            self.assertEqual(len(list((root / 'local/chesskit-backups').iterdir())), 1)
            shutil.rmtree(root)


if __name__ == '__main__':
    unittest.main()
