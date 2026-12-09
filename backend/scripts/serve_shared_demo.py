"""Sirve el frontend compilado y la API de la demostración en un puerto de loopback."""
import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from fastapi.staticfiles import StaticFiles


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', help='Origen HTTPS exacto del enlace para visitas.')
    args = parser.parse_args()
    backend = Path(__file__).resolve().parents[1]
    dist = backend.parent / 'frontend' / 'dist'
    database = backend.parent / 'tmp' / 'shared-demo' / 'demo.sqlite3'
    if not (dist / 'index.html').is_file():
        parser.error('Compila el frontend con npm run build desde frontend.')
    if not database.is_file():
        parser.error('Primero ejecuta backend/scripts/prepare_shared_demo.py.')
    origin = (args.origin or '').rstrip('/')
    if origin:
        parsed = urlsplit(origin)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment:
            parser.error('Indica solo el origen HTTPS público.')
    os.environ.update(JURIDIA_DATABASE_URL='sqlite:///' + database.as_posix(),
                      JURIDIA_ALLOWED_ORIGINS=origin or 'http://127.0.0.1:8217',
                      JURIDIA_SECURE_COOKIES='true', JURIDIA_ADMIN_EMAILS='', JURIDIA_DEV_PORT_OFFSET='0')
    sys.path.insert(0, str(backend))
    from app.main import app

    app.state.shared_demo = True
    if origin and parsed.hostname.endswith('-8217.app.github.dev'):
        app.state.codespace_host = parsed.hostname
    app.mount('/', StaticFiles(directory=dist, html=True), name='frontend')
    uvicorn.run(app, host='127.0.0.1', port=8217, proxy_headers=False)


if __name__ == '__main__':
    main()
