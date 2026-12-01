"""Disposable official HealthLog startup with throwaway keys: migrations, restart, no outbound checks."""

import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from unittest.mock import patch
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
import config
import healthlog
import runtime


def main():
    docker = runtime.docker_prefix()
    project = 'ohara-healthlog-smoke-' + uuid.uuid4().hex[:10]
    # Test-only values for a database that is deleted below; never production inputs.
    fixture = {
        'HEALTHLOG_DB_PASSWORD': secrets.token_hex(16),
        'HEALTHLOG_ENCRYPTION_KEY': secrets.token_hex(32),
        'HEALTHLOG_API_TOKEN_HMAC_KEY': secrets.token_hex(32),
    }
    with tempfile.TemporaryDirectory(prefix=project) as d:
        root = Path(d)
        c = config.load(ROOT / '.env.example')
        with patch.object(healthlog, 'secrets', return_value=dict(fixture)):
            model = json.loads(
                healthlog.compose(c, ROOT, ['config', '--format', 'json'], capture=True)
            )
        healthlog.validate_model(model, c, ROOT, fixture)
        model['name'] = project
        model['services']['app']['ports'][0]['published'] = '0'
        # Production binds prepared host directories; the disposable copy uses
        # project volumes, which take their ownership from the images.
        model['services']['app']['volumes'] = [
            {'type': 'volume', 'source': 'backups', 'target': '/var/lib/healthlog/backups'}
        ]
        model['services']['db']['volumes'] = [
            {'type': 'volume', 'source': 'postgres', 'target': '/var/lib/postgresql'}
        ]
        model['volumes'] = {'backups': {}, 'postgres': {}}
        file = root / 'compose.json'
        file.write_text(json.dumps(model))
        file.chmod(0o600)
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            in {'PATH', 'HOME', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'XDG_RUNTIME_DIR'}
        }
        env['COMPOSE_DISABLE_ENV_FILE'] = '1'

        def compose(args, timeout=1200):
            return runtime.run(
                docker
                + ['compose', '--env-file', '/dev/null', '-p', project, '-f', str(file)]
                + args,
                env=env,
                capture=True,
                timeout=timeout,
            )

        def get(path):
            port = compose(['port', 'app', '3000']).strip().rsplit(':', 1)[1]
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f'http://127.0.0.1:{port}{path}', timeout=20) as response:
                return response.status, json.loads(response.read())

        def tables():
            return int(
                compose(
                    [
                        'exec',
                        '-T',
                        'db',
                        'psql',
                        '-U',
                        'healthlog',
                        '-d',
                        'healthlog',
                        '-Atc',
                        "select count(*) from pg_tables where schemaname = 'public'",
                    ]
                ).strip()
            )

        try:
            compose(['up', '-d', '--wait', '--wait-timeout', '900'])
            status, _ = get('/api/health')
            assert status == 200, 'health endpoint failed'
            payload = get('/api/version')[1]
            version = payload.get('data', {}).get('version')
            pinned = healthlog.images(ROOT)['HEALTHLOG_IMAGE'].split(':v')[1].split('@')[0]
            assert version == pinned, f'running {payload}, pinned {pinned}'
            migrated = tables()
            assert migrated > 20, 'migrations did not create the schema'
            identity = compose(['exec', '-T', 'app', 'id', '-u']).strip()
            assert identity == str(healthlog.APP_OWNER[0]), (
                'app user differs from the reviewed image'
            )
            owner = compose(['exec', '-T', 'db', 'id', '-u', 'postgres']).strip()
            assert owner == str(healthlog.DATABASE_OWNER[0]), 'database user differs'
            flags = compose(
                [
                    'exec',
                    '-T',
                    'app',
                    'printenv',
                    'UPDATE_CHECK_DISABLED',
                    'PASSWORD_BREACH_CHECK_DISABLED',
                    'IP_GEO_LOOKUP_DISABLED',
                ]
            )
            assert flags.split() == ['1', '1', '1'], 'outbound requests are not all disabled'
            compose(['up', '-d', '--force-recreate', '--wait', '--wait-timeout', '900'])
            assert get('/api/health')[0] == 200, 'health endpoint failed after recreation'
            assert tables() == migrated, 'schema changed across recreation'
            print(
                f'PASS: official HealthLog {version} and PostgreSQL 18 start with throwaway keys, '
                f'migrate {migrated} tables, keep state across recreation, run as the reviewed '
                'users and have the three automatic outbound requests disabled.'
            )
        finally:
            compose(['down', '--volumes', '--remove-orphans'], timeout=300)


if __name__ == '__main__':
    main()
