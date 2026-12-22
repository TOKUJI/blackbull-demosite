"""BlackBull Demo — live demonstration site for the BlackBull web framework.

Runs on BlackBull's built-in server. Production terminates TLS at Alwaysdata's
Apache edge, which reverse-proxies plain HTTP/1.1 to the Service on :8300.
"""

from __future__ import annotations

import hashlib
import json
import socket
import sys
import time
from collections import deque
from http import HTTPStatus
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Any

import blackbull
from blackbull import (BlackBull, Connection, Event, Header, JSONResponse,
                       QUERY, RedirectResponse, Response)
from blackbull.middleware import Compression
from blackbull_htcpcp import HtcpcpExtension

from blackbull_demo.templates import render_dashboard

_START_TIME: float = time.time()
_HOSTNAME: str = socket.gethostname()
_APP_VERSION: str = version('blackbull-demo')

# In-memory ring buffer for dashboard statistics (replaces stats.py).
_stats: dict[str, Any] = {'buf': deque(maxlen=50), 'total': 0}

_PACKAGE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _PACKAGE_DIR.parents[1]
_CHANGELOG: dict[str, dict] = json.loads((_PACKAGE_DIR / 'changelog.json').read_text())
_SITEMAP_TEMPLATE: str = (_PACKAGE_DIR / 'sitemap.xml').read_text()

# robots.txt is a permission file, so shared caches revalidate it hourly;
# sitemap.xml only changes with a deploy.
_ROBOTS_MAX_AGE = 3600
_SITEMAP_MAX_AGE = 86400

_ROUTE_NOTES = {
    'QUERY /api/changelog': 'QUERY demo (RFC 9110)',
    'BREW /pot': 'HTCPCP BREW', 'PROPFIND /pot': 'HTCPCP PROPFIND',
    'WHEN /pot': 'HTCPCP WHEN', 'POST /pot': 'HTCPCP BREW (POST)',
    'GET /pot': 'HTCPCP GET', 'GET /pot/when': 'HTCPCP when',
    'BREW /teapot': 'HTCPCP-TEA BREW', 'PROPFIND /teapot': 'HTCPCP-TEA PROPFIND',
    'WHEN /teapot': 'HTCPCP-TEA WHEN', 'POST /teapot': 'HTCPCP-TEA BREW (POST)',
    'GET /teapot': 'HTCPCP-TEA GET', 'GET /teapot/when': 'HTCPCP-TEA when',
}


def create_app() -> BlackBull:
    """Create and configure the BlackBull demo application.

    Returns a fully-wired ``BlackBull`` instance ready for ``app.run()``.
    """
    app = BlackBull()

    @app.on('request_completed')
    async def _record(event: Event):
        d = event.detail
        status = d.get('status')
        _stats['buf'].append({
            'time': time.strftime('%H:%M:%S', time.gmtime()) + ' UTC',
            'method': d.get('method', '?'),
            'path': d.get('path', '/'),
            'status': int(status) if status not in ('-', None) else 0,
            'http_version': d.get('http_version', '1.1'),
            'elapsed_ms': round(float(d.get('duration_ms', 0.0)), 2),
            'bytes': int(d.get('response_bytes', 0) or 0),
            'user_agent': d['conn'].headers.get(b'user-agent', b'').decode(
                'utf-8', errors='replace')[:60],
        })
        _stats['total'] += 1

    app.use(Compression())

    # Production serves static files only through an opted-in mount.
    app.static('/static', _ROOT_DIR / 'static', production=True)

    @app.route(path='/favicon.ico')
    async def favicon():
        """Redirect legacy /favicon.ico requests to the SVG favicon.

        Browsers that don't recognise ``<link rel="icon">`` with SVG
        fall back to requesting ``/favicon.ico`` from the origin root.
        """
        return RedirectResponse('/static/favicon.svg', status=HTTPStatus.MOVED_PERMANENTLY)

    @app.route(path='/robots.txt', methods=['GET', 'HEAD'])
    async def robots_txt(
        conn: Connection,
        forwarded: Annotated[str, Header('x-forwarded-host')] = '',
        host: Annotated[str, Header('host')] = 'localhost',
    ):
        """Serve robots.txt with Sitemap directive."""
        body = (
            'User-agent: *\n'
            'Disallow: /static/\n'
            'Disallow: /api/\n'
            'Allow: /\n'
            f'Sitemap: https://{forwarded or host}/sitemap.xml\n'
        )
        return _cacheable(conn, body, 'text/plain', _ROBOTS_MAX_AGE)


    @app.route(path='/')
    async def dashboard(conn: Connection):
        """HTML dashboard — human-facing landing page."""
        return render_dashboard(
            version=blackbull.__version__,
            hostname=_HOSTNAME,
            http_version=('HTTP/2 (h2)' if conn.http_version == '2'
                          else f'HTTP/{conn.http_version or "1.1"}'),
            routes=_get_route_list(app),
            stats=_build_stats_dict(),
        )

    @app.route(path='/health')
    async def health():
        """Machine-readable JSON health check."""
        return {
            'status': 'ok',
            'version': blackbull.__version__,
            'app_version': _APP_VERSION,
            'uptime': round(time.time() - _START_TIME, 2),
            'hostname': _HOSTNAME,
        }

    @app.route(path='/stats.json')
    async def stats_json():
        """JSON export of in-memory statistics."""
        return _build_stats_dict()

    @app.route(path='/api/echo/{name}')
    async def echo(name: str):
        """Path-parameter routing demo."""
        return {'echo': name}

    @app.route(path='/api/square/{n:int}')
    async def square(n: int):
        """Type-coercion demo — ``int`` converter on ``{n:int}``."""
        return {'n': n, 'square': n * n}

    @app.route(path='/api/info')
    async def info():
        """Auto ``dict`` → ``JSONResponse`` demo."""
        return {
            'framework': 'BlackBull',
            'version': blackbull.__version__,
            'python': sys.version.split()[0],
        }

    @app.route(path='/api/headers')
    async def echo_headers(conn: Connection):
        """httpbin-style request-header echo."""
        return {
            'method': conn.method,
            'path': conn.path,
            'headers': {k.decode('latin-1').lower(): v.decode('latin-1', errors='replace')
                        for k, v in conn.headers},
        }

    @app.route(
        path='/api/methods',
        methods=['GET', 'POST', 'PUT', 'DELETE'],
    )
    async def methods_demo(conn: Connection, body: bytes = b''):
        """Method-based routing demo — one path, four HTTP methods."""
        return {
            'method': conn.method,
            'message': f'Handled {conn.method} request',
            'body_preview': (
                body.decode('utf-8', errors='replace')[:100] or None
                if conn.method in ('POST', 'PUT') else None
            ),
        }

    @app.route(path='/api/changelog', methods=QUERY)
    async def query_changelog(conn: Connection):
        """QUERY method demo — search BlackBull changelog by version.

        Send a JSON body with ``{"version": "0.59.0"}`` to retrieve
        the changelog entry for that version.  An empty body or
        missing ``version`` key returns the list of available versions.
        """
        try:
            body = await conn.json() or {}
            return {'version': body['version'],
                    'changelog': _CHANGELOG[body['version']]}
        except KeyError:
            return {'available_versions': sorted(_CHANGELOG.keys(), reverse=True)}

    @app.route(path='/sitemap.xml', methods=['GET', 'HEAD'])
    async def sitemap_xml(
        conn: Connection,
        forwarded: Annotated[str, Header('x-forwarded-host')] = '',
        host: Annotated[str, Header('host')] = 'localhost',
    ):
        """Serve sitemap.xml — template with dynamic base URL."""
        body = _SITEMAP_TEMPLATE.replace('{base}', f'https://{forwarded or host}')
        return _cacheable(conn, body, 'application/xml; charset=utf-8', _SITEMAP_MAX_AGE)

    HtcpcpExtension(app=app, pot_type='coffee')                     # /pot
    HtcpcpExtension(app=app, pot_type='teapot', path='/teapot')     # /teapot

    # -- OpenAPI / Swagger UI ---------------------------------------------
    # MUST be called *after* all route registrations.
    app.enable_openapi(
        title='BlackBull Demo',
        version=blackbull.__version__,
        description='Live demo of the BlackBull web framework (native Connection, ASGI 3.0 interop).',
    )

    @app.on_error(404)
    async def _handle_404(conn, receive, send):
        await send(JSONResponse({'error': 'not found'}, status=HTTPStatus.NOT_FOUND))

    @app.on_error(Exception)
    async def _handle_500(conn, receive, send):
        await send(JSONResponse(
            {'error': 'internal server error'},
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        ))

    return app


def _build_stats_dict() -> dict[str, Any]:
    recent = list(reversed(_stats['buf']))
    average = (round(sum(r['elapsed_ms'] for r in recent) / len(recent), 2)
               if recent else 0.0)
    return {
        'total_requests': _stats['total'],
        'avg_response_time_ms': average,
        'uptime_seconds': round(time.time() - _START_TIME, 2),
        'recent_requests': recent,
    }


def _cacheable(conn: Connection, body: str, content_type: str, max_age: int) -> Response:
    etag = f'W/"{hashlib.sha256(body.encode()).hexdigest()[:16]}"'
    headers = {'ETag': etag,
               'Cache-Control': f'public, max-age={max_age}',
               'Vary': 'X-Forwarded-Host'}
    field = conn.headers.get_combined(b'if-none-match') or b''
    if _etag_matches(field, etag):
        return Response(b'', status=HTTPStatus.NOT_MODIFIED,
                        content_type=content_type, headers=headers)
    return Response(body, content_type=content_type, headers=headers)


def _etag_matches(field: bytes, etag: str) -> bool:
    header = field.decode('latin-1').strip()
    if header == '*':
        return True
    target = etag.removeprefix('W/')
    return any(token.strip().removeprefix('W/') == target
               for token in header.split(','))


def _get_route_list(app: BlackBull) -> list[dict[str, str]]:
    routes = [
        {'method': ri.method, 'path': ri.path,
         'note': _ROUTE_NOTES.get(f'{ri.method} {ri.path}', '')}
        for ri in app.get_routes()
    ]
    # static → parameterised → /pot → /teapot
    routes.sort(key=lambda r: (
        2 if r['path'].startswith('/teapot') else
        1 if r['path'].startswith('/pot') else 0,
        1 if '{' in r['path'] else 0, r['path'], r['method']))
    return routes


app = create_app()

if __name__ == '__main__':
    import subprocess

    _certfile = Path('certs/cert.pem')
    _keyfile = Path('certs/key.pem')
    if _certfile.exists() and _keyfile.exists():
        _bb_cli = str(Path(sys.executable).parent / 'blackbull')
        subprocess.Popen(
            [_bb_cli, 'blackbull_demo.app:app',
             '--bind', ':8443', '--certfile', str(_certfile), '--keyfile', str(_keyfile)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        print('HTTPS (HTTP/2) → https://localhost:8443')
    print('HTTP (HTTP/1.1) → http://localhost:8000')
    create_app().run(port=8000, max_connections=20)
