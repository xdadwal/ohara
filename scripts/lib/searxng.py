"""LAN name of the main stack's SearXNG."""

import adguard


def hostname(c):
    return 'searxng.' + c['DOMAIN']


def dns(c, root):
    adguard.ensure_rewrite(
        c,
        root,
        hostname(c),
        'Conflicting or disabled SearXNG DNS rewrite; preserve and review',
    )
    print('Exact SearXNG LAN DNS rewrite present; other records preserved.')
