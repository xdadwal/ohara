"""Optional public Chesskit: a static chess-analysis site built from a pinned commit.

The image is built locally (upstream publishes none). It holds no data, reads no
private input and reaches no other container. The engines run in visitors'
browsers, which call lichess.org and api.chess.com themselves to import games.
"""

import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.request

import adguard
import config
import homepage_services
import nginx_site
import runtime

PORT = 8090
PROJECT = 'ohara-chesskit'
KEYS = {'CHESSKIT_COMMIT', 'CHESSKIT_NODE_IMAGE', 'CHESSKIT_NGINX_IMAGE'}
PATTERNS = {
    'CHESSKIT_COMMIT': r'[0-9a-f]{40}',
    'CHESSKIT_NODE_IMAGE': r'node:22\.[0-9.]+-slim@sha256:[0-9a-f]{64}',
    'CHESSKIT_NGINX_IMAGE': r'nginxinc/nginx-unprivileged:[0-9.]+-alpine@sha256:[0-9a-f]{64}',
}
CERTIFICATE = '/etc/letsencrypt/live/ohara-wildcard/fullchain.pem'
KEY = '/etc/letsencrypt/live/ohara-wildcard/privkey.pem'
SITE = Path('/etc/nginx/conf.d/ohara-chesskit.conf')
MARKER = '# Managed by scripts/chesskit proxy;'
# Pages and one engine file that must carry the cross-origin isolation headers.
PATHS = ('/', '/play', '/database', '/engines/stockfish-11.js')
ISOLATION = {
    'Cross-Origin-Embedder-Policy': 'require-corp',
    'Cross-Origin-Opener-Policy': 'same-origin',
}


def pins(root):
    """The reviewed commit and base images; every value exact and immutable."""
    values = config.parse(root / 'versions/chesskit.env', KEYS)
    for key, pattern in PATTERNS.items():
        if not re.fullmatch(pattern, values[key]):
            raise ValueError(key + ': use a full commit SHA or an image tag pinned by digest')
    return values


def hostname(c):
    return 'chess.' + c['DOMAIN']


def compose(root, args, *, capture=False, timeout=60):
    return runtime.project_compose(
        root, 'compose/chesskit.yaml', pins(root), args, capture=capture, timeout=timeout
    )


def check(root):
    """Refuse a project that gained a mount, a public port, privileges or a network."""
    model = json.loads(compose(root, ['config', '--format', 'json'], capture=True))
    if model.get('name') != PROJECT or set(model['services']) != {'chesskit'}:
        raise ValueError('Unexpected Chesskit project inventory')
    s = model['services']['chesskit']
    values = pins(root)
    ports = {(p.get('host_ip'), int(p['published']), int(p['target'])) for p in s.get('ports', [])}
    if (
        ports != {('127.0.0.1', PORT, 8080)}
        or s.get('image') != 'ohara-chesskit:' + values['CHESSKIT_COMMIT']
        or s.get('build', {}).get('args') != values
        or s.get('volumes')
        or s.get('environment')
        or s.get('env_file')
        or s.get('privileged')
        or s.get('network_mode')
        or s.get('read_only') is not True
        or s.get('cap_drop') != ['ALL']
        or s.get('cap_add')
        or 'no-new-privileges:true' not in s.get('security_opt', [])
        or set(s.get('networks', {'default': None})) != {'default'}
    ):
        raise ValueError('Chesskit must stay a read-only loopback site with no mounts or inputs')
    print('Chesskit configuration valid')


def _get(path):
    """One local request, never through a proxy: (status, headers)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(f'http://127.0.0.1:{PORT}{path}', method='HEAD')
    with opener.open(request, timeout=10) as response:
        return response.status, response.headers


def status(root):
    rows = compose(root, ['ps', '--format', 'json'], capture=True)
    rows = [json.loads(line) for line in rows.splitlines() if line.strip()]
    if len(rows) != 1 or rows[0].get('State') != 'running' or rows[0].get('Health') != 'healthy':
        raise RuntimeError('Chesskit is not running and healthy; run scripts/chesskit up')
    for path in PATHS:
        code, headers = _get(path)
        if code != 200 or any(headers.get(k) != v for k, v in ISOLATION.items()):
            raise RuntimeError('Chesskit ' + path + ' lacks a 200 with cross-origin isolation')
    print(f'Chesskit healthy on loopback port {PORT}; pages and engines are cross-origin isolated.')


def render(c, root):
    text = (root / 'configs/nginx/chesskit.template').read_text()
    for key, value in {
        'CHESSKIT_HOST': hostname(c),
        'CHESSKIT_PORT': str(PORT),
        'CERTIFICATE': CERTIFICATE,
        'CERTIFICATE_KEY': KEY,
    }.items():
        text = text.replace('${' + key + '}', value)
    return text


def proxy(c, root):
    """Install the public HTTPS route; back up, test and reload, restoring on failure."""
    if os.geteuid() != 0:
        raise ValueError('Administrator access is required: sudo scripts/chesskit proxy')
    name = hostname(c)
    for path in (CERTIFICATE, KEY):
        if not Path(path).is_file():
            raise ValueError('The existing wildcard certificate is required: ' + path)
    runtime.run(
        [
            'openssl',
            'verify',
            '-CApath',
            '/etc/ssl/certs',
            '-untrusted',
            CERTIFICATE,
            '-verify_hostname',
            name,
            CERTIFICATE,
        ]
    )
    runtime.run(['openssl', 'x509', '-in', CERTIFICATE, '-noout', '-checkend', '86400'])
    status(root)
    if SITE.is_symlink():
        raise ValueError('Refusing to replace a symlink Nginx configuration')
    for path in SITE.parent.glob('*.conf'):
        if path == SITE:
            continue
        names = re.findall(r'\bserver_name\s+([^;]+);', path.read_text())
        if any(name in nameset.split() for nameset in names):
            raise ValueError('Another Nginx file already defines ' + name + '; review it first')
    runtime.run([nginx_site.NGINX, '-t'])
    previous, mode, owner = nginx_site.existing(SITE)
    if previous is not None and not previous.startswith(MARKER.encode()):
        raise ValueError('Existing Chesskit Nginx configuration is unmanaged; review it first')
    if previous is not None:
        backup_dir = Path('/var/backups/ohara')
        backup_dir.mkdir(mode=0o700, exist_ok=True)
        descriptor, backup = tempfile.mkstemp(prefix='ohara-chesskit-', dir=backup_dir)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(previous)
        print('Previous Chesskit route backed up to ' + backup)
    nginx_site.install(
        SITE,
        lambda: render(c, root).encode(),
        previous,
        mode,
        owner,
        prefix='.ohara-chesskit-',
        failure='Chesskit route activation failed; previous Nginx configuration restored',
    )
    print('Public Chesskit HTTPS active at https://' + name + '; other routes preserved.')


def homepage(c, root):
    path, before, data = homepage_services.read(c)
    if homepage_services.cards(data, 'Chesskit'):
        print('Existing Chesskit Homepage card preserved.')
        return
    homepage_services.group(data, 'Personal').append(
        {
            'Chesskit': {
                'icon': 'mdi-chess-knight',
                'href': 'https://' + hostname(c),
                'description': 'Chess analysis with Stockfish',
            }
        }
    )
    homepage_services.backup(
        root
        / 'local/chesskit-backups'
        / datetime.datetime.now().strftime('%Y%m%d-%H%M%S-homepage'),
        before,
    )
    # Replace file contents without changing existing ownership/mode.
    path.write_text(homepage_services.dump(data))
    print('Homepage Chesskit card added to Personal; existing cards/widgets preserved.')


def dns(c, root):
    adguard.ensure_rewrite(
        c,
        root,
        hostname(c),
        'Conflicting or disabled Chesskit DNS rewrite; preserve and review',
    )
    print('Exact Chesskit LAN DNS rewrite present; other records preserved.')
