"""Run free-tier migrations with a direct connection, then start the web server."""
import os
from pathlib import Path
import subprocess
import sys


def main():
    os.chdir(Path(__file__).resolve().parent)
    direct_url = os.environ.get('DATABASE_URL_UNPOOLED')
    if not direct_url:
        raise SystemExit('DATABASE_URL_UNPOOLED is required for preview migrations')
    migration_env = {**os.environ, 'DATABASE_URL': direct_url}
    subprocess.run([sys.executable, 'manage.py', 'migrate', '--noinput'],
                   env=migration_env, check=True)
    os.execvp('gunicorn', ['gunicorn', 'config.wsgi:application',
                         '--bind', '0.0.0.0:' + os.environ.get('PORT', '8000'),
                         '--workers', '1', '--timeout', '60'])


if __name__ == '__main__':
    main()
