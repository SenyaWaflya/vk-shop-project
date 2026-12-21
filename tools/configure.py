"""Generate private local credentials once. Existing .env files are never replaced."""

import secrets
from pathlib import Path

base = Path(__file__).resolve().parents[1]
with (base / '.env').open('x') as out:
    (base / '.env').chmod(0o600)
    for line in (base / '.env.example').read_text().splitlines():
        if line.partition('=')[0] in ('DB_PASSWORD', 'MINIO_ROOT_PASSWORD', 'BOT_KEY', 'FILE_KEY', 'ADMIN_KEY'):
            line += secrets.token_urlsafe(32)
        print(line, file=out)
