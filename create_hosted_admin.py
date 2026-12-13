"""Create an administrator in the hosted database without saving its credentials."""
import getpass
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


def main():
    connection = getpass.getpass('Paste the Neon DIRECT database URL (hidden): ').strip()
    parsed = urlsplit(connection)
    if parsed.scheme not in ('postgres', 'postgresql') or not parsed.hostname:
        raise SystemExit('Enter a valid PostgreSQL connection URL.')
    if '-pooler.' in parsed.hostname:
        raise SystemExit('Use the direct connection URL, with connection pooling disabled.')
    query = dict(parse_qsl(parsed.query))
    query['sslmode'] = 'require'
    connection = urlunsplit(parsed._replace(query=urlencode(query)))
    environment = {**os.environ, 'DATABASE_URL': connection, 'DJANGO_DEBUG': 'true'}
    backend = Path(__file__).resolve().parent / 'backend'
    ready = subprocess.run([sys.executable, 'manage.py', 'migrate', '--check'],
                           cwd=backend, env=environment)
    if ready.returncode:
        raise SystemExit('The hosted database is not ready. Check the deployment first.')
    raise SystemExit(subprocess.run([sys.executable, 'manage.py', 'createsuperuser'],
                                    cwd=backend, env=environment).returncode)


if __name__ == '__main__':
    main()
