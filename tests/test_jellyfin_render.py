import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import jellyfin_render
import runtime

DEVICE = '/dev/dri/renderD128'


def model(c):
    return json.loads(
        runtime.compose(
            c,
            ROOT,
            ['config', '--no-env-resolution', '--format', 'json'],
            capture=True,
            docker=['docker'],
        )
    )


class JellyfinRenderTests(unittest.TestCase):
    def test_configuration_accepts_only_a_render_node(self):
        text = (ROOT / '.env.example').read_text()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / '.env'
            p.write_text(text + '\nJELLYFIN_RENDER_DEVICE=' + DEVICE + '\n')
            self.assertEqual(config.load(p)['JELLYFIN_RENDER_DEVICE'], DEVICE)
            for value in [
                '/dev/dri/card0',
                '/dev/sda',
                '/dev/dri/../sda',
                '/dev/dri/renderD128:/dev/sda',
                'renderD128',
            ]:
                p.write_text(text + '\nJELLYFIN_RENDER_DEVICE=' + value + '\n')
                with self.subTest(value=value), self.assertRaises(ValueError):
                    config.load(p)

    def test_unset_adds_nothing(self):
        c = config.load(ROOT / '.env.example')
        self.assertNotIn('JELLYFIN_RENDER_DEVICE', c)
        self.assertEqual(jellyfin_render.override(c, ROOT), [])
        self.assertEqual(jellyfin_render.environment(c), {})
        with patch.object(jellyfin_render.os, 'lstat') as lstat:
            services = model(c)['services']
        lstat.assert_not_called()
        for service in services.values():
            self.assertFalse(service.get('devices'))
            self.assertFalse(service.get('group_add'))

    def test_group_comes_from_the_device_node(self):
        c = {'JELLYFIN_RENDER_DEVICE': DEVICE}
        node = os.stat_result((stat.S_IFCHR | 0o660, 0, 0, 1, 0, 992, 0, 0, 0, 0))
        with patch.object(jellyfin_render.os, 'lstat', return_value=node) as lstat:
            self.assertEqual(jellyfin_render.environment(c), {'JELLYFIN_RENDER_GID': '992'})
        lstat.assert_called_once_with(DEVICE)

    def test_unusable_device_is_refused(self):
        with tempfile.NamedTemporaryFile() as regular:
            # Missing; a regular file; a character device owned by the root group.
            for device in [regular.name + '-missing', regular.name, '/dev/null']:
                with self.subTest(device=device), self.assertRaises(ValueError):
                    jellyfin_render.group({'JELLYFIN_RENDER_DEVICE': device})

    def test_only_jellyfin_gains_the_device_and_group(self):
        plain = config.load(ROOT / '.env.example')
        c = dict(plain, JELLYFIN_RENDER_DEVICE=DEVICE)
        with patch.object(jellyfin_render, 'group', return_value='992'):
            services = model(c)['services']
            runtime.validate_model({'services': services}, c)
        before = model(plain)['services']
        jellyfin = services['jellyfin']
        self.assertEqual(
            [(d['source'], d['target']) for d in jellyfin['devices']], [(DEVICE, DEVICE)]
        )
        self.assertEqual(jellyfin['group_add'], ['992'])
        self.assertFalse(jellyfin.get('privileged'))
        self.assertEqual(jellyfin['cap_drop'], ['ALL'])
        rest = {k: v for k, v in jellyfin.items() if k not in ('devices', 'group_add')}
        self.assertEqual(rest, before['jellyfin'])
        for name in services.keys() - {'jellyfin'}:
            self.assertEqual(services[name], before[name])

    def test_model_rejects_any_other_device_mapping(self):
        plain = config.load(ROOT / '.env.example')
        services = model(plain)['services']
        mapping = [{'source': DEVICE, 'target': DEVICE, 'permissions': 'rwm'}]
        cases = [
            (plain, 'jellyfin', mapping),  # not configured
            (dict(plain, JELLYFIN_RENDER_DEVICE=DEVICE), 'radarr', mapping),
            (
                dict(plain, JELLYFIN_RENDER_DEVICE=DEVICE),
                'jellyfin',
                [{'source': '/dev/sda', 'target': DEVICE, 'permissions': 'rwm'}],
            ),
        ]
        for c, name, devices in cases:
            changed = json.loads(json.dumps(services))
            changed[name]['devices'] = devices
            if name != 'jellyfin' and c.get('JELLYFIN_RENDER_DEVICE'):
                changed['jellyfin']['devices'] = mapping
            with self.subTest(name=name), self.assertRaises(ValueError):
                runtime.validate_model({'services': changed}, c)


if __name__ == '__main__':
    unittest.main()
