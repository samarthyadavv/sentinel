"""Run interactively on your VM. Writes secrets locally, never prints them."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import quote, urlparse


def dotenv(value):
    if any(c in value for c in ('\n', '\r', '\x00')):
        raise ValueError('Environment values cannot contain line breaks or NUL')
    return json.dumps(value, ensure_ascii=False).replace("$", "$$")


def configure():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--domain', required=True, help='Domain/subdomain pointing to this VM, without https://')
    args = parser.parse_args()
    domain = args.domain.lower().strip()
    if not re.fullmatch(r'(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}', domain):
        parser.error('Provide a DNS hostname, for example sentinel.example.com')
    path = Path(__file__).resolve().parents[1] / '.env.production'
    if path.exists():
        parser.error('.env.production already exists; edit it securely instead of rotating stored database credentials')
    discovery = input('OIDC HTTPS discovery URL: ').strip()
    parsed = urlparse(discovery)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        parser.error('OIDC discovery must be a trusted HTTPS URL')
    client_id = input('OIDC client ID: ').strip()
    client_secret = getpass.getpass('OIDC client secret (hidden): ')
    if not client_id or not client_secret:
        parser.error('OIDC client credentials are required; no login bypass is supported')
    password = secrets.token_urlsafe(36)
    values = {
        'PUBLIC_DOMAIN': domain,
        'BASE_URL': 'https://' + domain,
        'PORT': '8000',
        'ENVIRONMENT': 'production',
        'POSTGRES_PASSWORD': password,
        'DATABASE_URL': f'postgresql+psycopg://sentinel:{quote(password, safe="")}@db:5432/sentinel',
        'REDIS_URL': 'redis://redis:6379/0',
        'SESSION_SECRET': secrets.token_urlsafe(48),
        'AI_MODE': 'mock',
        'OIDC_METADATA_URL': discovery,
        'OIDC_CLIENT_ID': client_id,
        'OIDC_CLIENT_SECRET': client_secret,
    }
    content = ''.join(f'{key}={dotenv(value)}\n' for key, value in values.items())
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(content)
    print('Created .env.production with mode 0600. No secrets were printed.')
    print(f'Register this OIDC callback: https://{domain}/api/auth/callback')
    print('AI_MODE is mock. Configure provider secrets separately if enabling real AI.')


if __name__ == '__main__':
    configure()
