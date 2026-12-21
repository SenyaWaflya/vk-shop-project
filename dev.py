"""Run a disposable offline shop against native PostgreSQL and a local S3 test server."""

import os
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from socket import create_connection

import httpx

ROOT = Path(__file__).resolve().parents[1]
PG = Path(os.environ.get('PG_BIN', Path(shutil.which('pg_ctl') or '/Library/PostgreSQL/17/bin/pg_ctl').parent))
BACKEND = 'http://127.0.0.1:18501'


def tool(name: str, app: str) -> str:
    return str(ROOT / ('vk-shop-' + name) / '.venv/bin' / app)


def wait(port: int, proc: subprocess.Popen) -> None:
    for _ in range(450):
        if proc.poll() is not None:
            raise RuntimeError('Не запустился сервис на порту ' + str(port))
        try:
            with create_connection(('127.0.0.1', port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(port)


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    if not (PG / 'initdb').exists():
        raise RuntimeError('Укажите PG_BIN для установленного PostgreSQL 17')
    for port in [18501, 18502, 18503, 18504, 18505, 18506]:
        try:
            with create_connection(('127.0.0.1', port), timeout=0.2):
                raise RuntimeError(f'Порт {port} занят')
        except OSError:
            pass
    if '--sync' in sys.argv:
        for service in ('backend', 'files', 'bot', 'admin'):
            subprocess.run(['uv', 'sync', '--frozen'], cwd=ROOT / ('vk-shop-' + service), check=True)
    with ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix='shop-', dir='/tmp')))
        data = tmp / 'db'
        password = secrets.token_urlsafe(24)
        (tmp / 'pw').write_text(password)
        subprocess.run(
            [
                PG / 'initdb',
                '-A',
                'scram-sha-256',
                '--pwfile',
                tmp / 'pw',
                '-D',
                data,
                '-U',
                'shop',
                '--locale=C',
                '-E',
                'UTF8',
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        subprocess.run(
            [PG / 'pg_ctl', '-D', data, '-l', tmp / 'log', '-o', f'-p 18506 -h 127.0.0.1 -k {tmp}', 'start'], check=True
        )
        stack.callback(subprocess.run, [PG / 'pg_ctl', '-D', data, '-m', 'fast', 'stop'])
        token, admin_key, file_key = [secrets.token_urlsafe() for _ in range(3)]
        common = dict(os.environ, VK_TOKEN='', LOCAL_UI='1', ADMIN_IDS='[10002]', SHOP_BACKEND_API_URL=BACKEND)

        def run(name, port, argv, **settings):
            proc = subprocess.Popen(
                [tool(name, argv[0]), *argv[1:]], cwd=ROOT / ('vk-shop-' + name), env={**common, **settings}
            )
            stack.callback(stop, proc)
            wait(port, proc)

        def serve(name, port, module='main', **env):
            run(
                name,
                port,
                ['uvicorn', module + ':app', '--host', '127.0.0.1', '--port', str(port), '--log-level', 'warning'],
                **env,
            )

        run('files', 18505, ['moto_server', '-H', '127.0.0.1', '-p', '18505'])
        serve(
            'files',
            18502,
            FILE_KEY=file_key,
            MINIO_BUCKET='demo',
            MINIO_ROOT_USER='local',
            MINIO_ROOT_PASSWORD=secrets.token_hex(),
            MINIO_API_URL='http://127.0.0.1:18505',
        )
        conf = dict(
            DATABASE_URL=f'postgresql+asyncpg://shop:{password}@127.0.0.1:18506/postgres',
            BOT_KEY=token,
            ADMIN_KEY=admin_key,
            FILE_KEY=file_key,
            PAYMENT_MODE='demo',
            DEMO_URL=BACKEND,
            FILES_URL='http://127.0.0.1:18502',
        )
        subprocess.run(
            [tool('backend', 'alembic'), 'upgrade', 'head'],
            env={**common, **conf},
            cwd=ROOT / 'vk-shop-backend',
            check=True,
        )
        serve('backend', 18501, **conf)
        serve('bot', 18503, 'demo', DEMO_VK_ID='10001', SERVICE_KEY=token)
        serve('admin', 18504, 'demo', DEMO_VK_ID='10002', SERVICE_KEY=admin_key)
        with httpx.Client(base_url=BACKEND, headers={'X-Service-Key': admin_key, 'X-VK-ID': '10002'}) as c:
            for brand, title, price, qty in [
                ('Орбита', 'S 128 ГБ', '34990.00', 6),
                ('Орбита', 'S Pro 256 ГБ', '49990.00', 4),
                ('Вектор', 'M 256 ГБ', '42990.00', 5),
            ]:
                c.post(
                    '/admin/products', json=dict(brand=brand, title=title, price=price, quantity=qty)
                ).raise_for_status()
        print('Покупатель http://127.0.0.1:18503 · Администратор http://127.0.0.1:18504', flush=True)
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        if '--test' in sys.argv:
            for name in ('backend', 'files', 'bot', 'admin', 'project'):
                print(f'Проверка vk-shop-{name}', flush=True)
                env = os.environ.copy()
                if name == 'backend':
                    env['TEST_DATABASE_URL'] = conf['DATABASE_URL']
                elif name == 'project':
                    env['SHOP_E2E'] = '1'
                subprocess.run(
                    [tool(name, 'python'), '-m', 'pytest', '-q', '--tb=short'],
                    cwd=ROOT / ('vk-shop-' + name),
                    env=env,
                    check=True,
                )
            return
        threading.Event().wait()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
