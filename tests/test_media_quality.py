import copy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/lib'))
import credential_fixtures
import media_quality

# Qualities outside the policy, as Radarr and Sonarr ship them.
OTHERS = {
    'Remux-1080p': {'minSize': 0, 'preferredSize': None, 'maxSize': None},
    'BR-DISK': {'minSize': 0, 'preferredSize': None, 'maxSize': None},
    'Bluray-720p': {'minSize': 0, 'preferredSize': 95, 'maxSize': 100},
    'DVD': {'minSize': 0, 'preferredSize': 20, 'maxSize': 50},
}


class QualityTests(unittest.TestCase):
    def test_restricts_nested_groups_and_preserves_custom_scores(self):
        profile = {
            'upgradeAllowed': True,
            'formatItems': [{'id': 42, 'score': 100}],
            'items': [
                {
                    'id': 1002,
                    'items': [
                        {'quality': {'name': n}, 'allowed': True}
                        for n in ['WEBDL-1080p', 'WEBRip-1080p', 'WEBDL-2160p']
                    ],
                },
                *[
                    {'quality': {'name': n}, 'allowed': True}
                    for n in [
                        'HDTV-1080p',
                        'Bluray-1080p',
                        'Remux-1080p',
                        'Raw-HD',
                        'BR-DISK',
                        'Bluray-720p',
                    ]
                ],
            ],
        }
        result = media_quality.configure(copy.deepcopy(profile))
        self.assertFalse(result['upgradeAllowed'])
        self.assertEqual(result['formatItems'], profile['formatItems'])

        def leaves(items):
            return [leaf for x in items for leaf in (leaves(x['items']) if x.get('items') else [x])]

        self.assertEqual(
            {x['quality']['name'] for x in leaves(result['items']) if x['allowed']},
            media_quality.ALLOWED,
        )
        self.assertEqual(media_quality.configure(copy.deepcopy(result)), result)

    def test_missing_service_profile_prevents_all_writes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            credential_fixtures.write(root)
            with patch.object(media_quality, 'Client') as client:
                client.return_value.call.return_value = []
                with self.assertRaisesRegex(ValueError, 'profile missing'):
                    media_quality.apply(root)
                self.assertTrue(
                    all(len(x.args) == 1 for x in client.return_value.call.call_args_list)
                )

    def test_applies_size_limits_without_searching_or_editing_titles(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            credential_fixtures.write(root)
            calls = []

            class Client:
                def __init__(self, url, key):
                    self.name = 'radarr' if '7878' in url else 'sonarr'

                def call(self, path, body=None, method=None):
                    calls.append((self.name, path, copy.deepcopy(body), method))
                    if path == '/api/v3/qualityprofile':
                        return [
                            {
                                'id': 4,
                                'name': 'HD-1080p',
                                'items': [{'quality': {'name': n}} for n in media_quality.ALLOWED],
                            }
                        ]
                    if path == '/api/v3/qualitydefinition':
                        return [
                            {'id': i, 'quality': {'name': n}, 'weight': i}
                            for i, n in enumerate(sorted(media_quality.ALLOWED), 1)
                        ] + [
                            {'id': i, 'quality': {'name': n}, **sizes}
                            for i, (n, sizes) in enumerate(OTHERS.items(), 11)
                        ]

            with patch.object(media_quality, 'Client', Client):
                media_quality.apply(root)
            written = {'radarr': {}, 'sonarr': {}}
            for name, path, body, method in calls:
                if method:
                    self.assertEqual(method, 'PUT')
                    self.assertTrue('/qualitydefinition/' in path or '/qualityprofile/' in path)
                if body and '/qualitydefinition/' in path:
                    written[name][body['quality']['name']] = (
                        body['minSize'],
                        body['preferredSize'],
                        body['maxSize'],
                    )
            for name, sizes in [('radarr', (8, 30, 79.47)), ('sonarr', (5, 20, 52.98))]:
                for quality in media_quality.ALLOWED:
                    self.assertEqual(written[name][quality], sizes)
            # Movies: a remux, a disc image and an oversized 720p rip take the same
            # maximum; a quality already inside it is not rewritten. Series: unchanged.
            self.assertEqual(
                {q: s for q, s in written['radarr'].items() if q not in media_quality.ALLOWED},
                {
                    'Remux-1080p': (0, 79.47, 79.47),
                    'BR-DISK': (0, 79.47, 79.47),
                    'Bluray-720p': (0, 79.47, 79.47),
                },
            )
            self.assertEqual(set(written['sonarr']), media_quality.ALLOWED)

    def test_bound_keeps_the_minimum_and_reports_only_real_changes(self):
        row = {'minSize': 3, 'preferredSize': 95, 'maxSize': 100}
        self.assertTrue(media_quality.bound(row, 79.47))
        self.assertEqual(row, {'minSize': 3, 'preferredSize': 79.47, 'maxSize': 79.47})
        self.assertFalse(media_quality.bound(row, 79.47))
        small = {'minSize': 0, 'preferredSize': 20, 'maxSize': 50}
        self.assertFalse(media_quality.bound(small, 79.47))
        self.assertEqual(small, {'minSize': 0, 'preferredSize': 20, 'maxSize': 50})
