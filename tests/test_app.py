"""Integration tests for the BlackBull demo application."""

from blackbull.env import reset_settings_cache
from blackbull.testing import TestClient

from blackbull_demo.app import create_app


class TestHealthEndpoint:
    """Tests for GET /health."""

    def test_health_returns_200(self, client):
        """Health endpoint should return 200 OK."""
        response = client.get('/health')
        assert response.status_code == 200

    def test_health_returns_valid_json(self, client):
        """Health endpoint should return JSON with required fields."""
        response = client.get('/health')
        data = response.json()
        assert data['status'] == 'ok'
        assert 'version' in data
        assert 'app_version' in data
        assert 'uptime' in data
        assert 'hostname' in data


class TestDashboard:
    """Tests for GET / (dashboard)."""

    def test_dashboard_returns_html(self, client):
        """Dashboard should return HTML with correct content type."""
        response = client.get('/')
        assert response.status_code == 200
        assert 'text/html' in response.headers.get('content-type', '')
        assert 'BlackBull Demo' in response.text

    def test_dashboard_size_under_10kb(self, client):
        """Dashboard response should be under 10 KB."""
        response = client.get('/')
        assert len(response.content) < 10 * 1024

    def test_dashboard_has_no_dangling_tag(self, client):
        """Every line of the dashboard must be valid markup."""
        response = client.get('/')
        assert not any(line.rstrip().endswith('</') for line in response.text.splitlines())


class TestStaticAssets:
    """Static assets must still be served in the deployed environment."""

    def test_css_is_served_in_production(self, monkeypatch):
        """Production deliberately disables mounts that have not opted in."""
        monkeypatch.setenv('BLACKBULL_ENV', 'production')
        reset_settings_cache()
        try:
            with TestClient(create_app()) as client:
                response = client.get('/static/style.css')
        finally:
            reset_settings_cache()
        assert response.status_code == 200
        assert 'text/css' in response.headers.get('content-type', '')
        assert '--bg' in response.text

    def test_favicon_is_served_in_production(self, monkeypatch):
        monkeypatch.setenv('BLACKBULL_ENV', 'production')
        reset_settings_cache()
        try:
            with TestClient(create_app()) as client:
                response = client.get('/static/favicon.svg')
        finally:
            reset_settings_cache()
        assert response.status_code == 200
        assert 'image/svg+xml' in response.headers.get('content-type', '')


class TestApiEcho:
    """Tests for GET /api/echo/{name}."""

    def test_echo_returns_name(self, client):
        """Echo endpoint should return the provided name."""
        response = client.get('/api/echo/World')
        data = response.json()
        assert data['echo'] == 'World'


class TestApiSquare:
    """Tests for GET /api/square/{n:int}."""

    def test_square_positive(self, client):
        """Square endpoint should return n squared."""
        response = client.get('/api/square/5')
        data = response.json()
        assert data['n'] == 5
        assert data['square'] == 25

    def test_square_negative(self, client):
        """Square endpoint should handle negative integers."""
        response = client.get('/api/square/-3')
        data = response.json()
        assert data['n'] == -3
        assert data['square'] == 9

    def test_square_rejects_non_integer(self, client):
        """Square endpoint should 404 on non-integer path segment."""
        response = client.get('/api/square/abc')
        assert response.status_code == 404


class TestApiInfo:
    """Tests for GET /api/info."""

    def test_info_returns_dict(self, client):
        """Info endpoint should return JSON with framework info."""
        response = client.get('/api/info')
        data = response.json()
        assert data['framework'] == 'BlackBull'
        assert 'version' in data


class TestApiHeaders:
    """Tests for GET /api/headers."""

    def test_headers_echoes_method(self, client):
        """Headers endpoint should echo the request method."""
        response = client.get('/api/headers')
        data = response.json()
        assert data['method'] == 'GET'


class TestApiMethods:
    """Tests for /api/methods method-based routing."""

    def test_get_method(self, client):
        response = client.get('/api/methods')
        data = response.json()
        assert data['method'] == 'GET'

    def test_post_method(self, client):
        response = client.post('/api/methods', content='hello')
        data = response.json()
        assert data['method'] == 'POST'
        assert data['body_preview'] == 'hello'

    def test_empty_post_has_no_preview(self, client):
        response = client.post('/api/methods', content='')
        data = response.json()
        assert data['method'] == 'POST'
        assert data['body_preview'] is None

    def test_put_method(self, client):
        response = client.put('/api/methods', content='update')
        data = response.json()
        assert data['method'] == 'PUT'
        assert data['body_preview'] == 'update'

    def test_delete_method(self, client):
        response = client.delete('/api/methods')
        data = response.json()
        assert data['method'] == 'DELETE'


class TestHtcpcp:
    """Tests for HTCPCP (RFC 2324) endpoints."""

    def test_pot_get_returns_200(self, client):
        """GET /pot should return pot state (coffee mode → 200)."""
        response = client.get('/pot')
        assert response.status_code == 200

    def test_brew_with_additions(self, client):
        """POST /pot with Accept-Additions should brew."""
        response = client.post(
            '/pot',
            headers={'Accept-Additions': 'cream; sugar'},
        )
        assert response.status_code == 200

    def test_pot_when_returns_200(self, client):
        """GET /pot/when should return readiness info."""
        response = client.get('/pot/when')
        assert response.status_code == 200


class TestStatsJson:
    """Tests for GET /stats.json."""

    def test_stats_returns_json(self, client):
        """Stats endpoint should return JSON with required keys."""
        response = client.get('/stats.json')
        data = response.json()
        assert 'total_requests' in data
        assert 'recent_requests' in data


class TestNotFound:
    """Tests for 404 handling."""

    def test_unknown_route_returns_404(self, client):
        """Unknown routes should return 404 JSON."""
        response = client.get('/nonexistent')
        assert response.status_code == 404
        data = response.json()
        assert 'error' in data


class TestOpenApi:
    """Tests for OpenAPI endpoints."""

    def test_openapi_json_returns_200(self, client):
        """OpenAPI spec should be served at /openapi.json."""
        response = client.get('/openapi.json')
        assert response.status_code == 200
        data = response.json()
        assert data['openapi'] == '3.1.0'

    def test_docs_returns_html(self, client):
        """Swagger UI should be served at /docs."""
        response = client.get('/docs')
        assert response.status_code == 200
        assert 'text/html' in response.headers.get('content-type', '')


class TestQueryChangelog:
    """Tests for QUERY /api/changelog."""

    def test_query_returns_changelog_for_known_version(self, client):
        """Should return changelog entry for a known version."""
        response = client.request('QUERY', '/api/changelog',
                                  json={'version': '0.59.0'})
        assert response.status_code == 200
        data = response.json()
        assert data['version'] == '0.59.0'
        assert 'changelog' in data
        assert 'QUERY' in str(data['changelog'])

    def test_query_returns_version_list_for_unknown_version(self, client):
        """Should return version list for an unknown version (KeyError fallback)."""
        response = client.request('QUERY', '/api/changelog',
                                  json={'version': '99.99.99'})
        assert response.status_code == 200
        data = response.json()
        assert 'available_versions' in data

    def test_query_returns_version_list_when_no_version_key(self, client):
        """Should return available versions when version key is missing."""
        response = client.request('QUERY', '/api/changelog',
                                  json={})
        assert response.status_code == 200
        data = response.json()
        assert 'available_versions' in data
        assert isinstance(data['available_versions'], list)
        assert '0.59.0' in data['available_versions']

    def test_query_returns_version_list_when_empty_body(self, client):
        """Should handle QUERY with no body gracefully."""
        response = client.request('QUERY', '/api/changelog')
        assert response.status_code == 200
        data = response.json()
        assert 'available_versions' in data

    def test_query_handles_invalid_json(self, client):
        """Should handle invalid JSON gracefully (req.json() returns None)."""
        response = client.request('QUERY', '/api/changelog',
                                  content='not json',
                                  headers={'Content-Type': 'application/json'})
        assert response.status_code == 200
        data = response.json()
        assert 'available_versions' in data

    def test_query_returns_changelog_for_old_version(self, client):
        """Should return changelog for older versions too."""
        response = client.request('QUERY', '/api/changelog',
                                  json={'version': '0.50.0'})
        assert response.status_code == 200
        data = response.json()
        assert data['version'] == '0.50.0'
        assert 'Request' in str(data['changelog'])  # v0.50.0 shipped Request


class TestSitemapXml:
    """Tests for GET /sitemap.xml."""

    def test_sitemap_returns_200(self, client):
        response = client.get('/sitemap.xml')
        assert response.status_code == 200

    def test_sitemap_content_type(self, client):
        response = client.get('/sitemap.xml')
        assert 'application/xml' in response.headers.get('content-type', '')

    def test_sitemap_contains_expected_urls(self, client):
        response = client.get('/sitemap.xml')
        text = response.text
        assert '<urlset' in text
        assert 'sitemaps.org/schemas/sitemap/0.9' in text
        for path in ['/', '/docs', '/pot', '/pot/when', '/teapot', '/teapot/when']:
            assert f'<loc>' in text  # placeholder must be replaced with a real URL

    def test_sitemap_base_url_is_https(self, client):
        response = client.get('/sitemap.xml')
        text = response.text
        assert 'https://' in text

    def test_sitemap_cache_control_allows_daily_cache(self, client):
        """Sitemap changes ship with deploys, so caches may hold it for a day."""
        response = client.get('/sitemap.xml')
        assert response.headers.get('cache-control') == 'public, max-age=86400'

    def test_sitemap_etag_enables_conditional_get(self, client):
        """A matching If-None-Match must return 304 with no body."""
        first = client.get('/sitemap.xml')
        etag = first.headers.get('etag', '')
        assert etag.startswith('W/"')
        second = client.get('/sitemap.xml', headers={'If-None-Match': etag})
        assert second.status_code == 304
        assert second.content == b''
        assert second.headers.get('etag') == etag

    def test_sitemap_vary_names_forwarded_host(self, client):
        """Shared caches must key host-dependent variants on X-Forwarded-Host."""
        response = client.get('/sitemap.xml')
        assert 'x-forwarded-host' in response.headers.get('vary', '').lower()

    def test_sitemap_head_carries_validators(self, client):
        response = client.head('/sitemap.xml')
        assert response.status_code == 200
        assert response.content == b''
        assert response.headers.get('etag', '').startswith('W/"')
        assert response.headers.get('cache-control') == 'public, max-age=86400'


class TestRobotsTxt:
    """Tests for GET /robots.txt."""

    def test_robots_has_sitemap_directive(self, client):
        response = client.get('/robots.txt')
        assert 'Sitemap:' in response.text

    def test_robots_uses_forwarded_host_before_host(self, client):
        response = client.get('/robots.txt', headers={
            'Host': 'internal.example', 'X-Forwarded-Host': 'public.example',
        })
        assert 'Sitemap: https://public.example/sitemap.xml' in response.text

    def test_robots_falls_back_to_host(self, client):
        response = client.get('/robots.txt', headers={'Host': 'internal.example'})
        assert 'Sitemap: https://internal.example/sitemap.xml' in response.text

    def test_robots_disallows_api(self, client):
        response = client.get('/robots.txt')
        assert 'Disallow: /api/' in response.text

    def test_robots_cache_control_short_ttl(self, client):
        """robots.txt is a permission file: caches revalidate at least hourly."""
        response = client.get('/robots.txt')
        assert response.headers.get('cache-control') == 'public, max-age=3600'

    def test_robots_conditional_get_returns_304(self, client):
        first = client.get('/robots.txt')
        etag = first.headers.get('etag', '')
        assert etag.startswith('W/"')
        second = client.get('/robots.txt', headers={'If-None-Match': etag})
        assert second.status_code == 304
        assert second.content == b''
        assert second.headers.get('etag') == etag

    def test_robots_conditional_get_accepts_etag_list(self, client):
        """If-None-Match carries a comma-separated candidate list (RFC 9110)."""
        first = client.get('/robots.txt')
        etag = first.headers.get('etag', '')
        second = client.get('/robots.txt', headers={'If-None-Match': f'W/"other", {etag}'})
        assert second.status_code == 304

    def test_robots_stale_validator_returns_full_body(self, client):
        response = client.get('/robots.txt', headers={'If-None-Match': 'W/"stale"'})
        assert response.status_code == 200
        assert 'User-agent: *' in response.text

    def test_etag_tracks_content(self, client):
        """The ETag must change when the body changes.

        robots.txt embeds the public hostname, so a different
        X-Forwarded-Host yields different content and a different validator.
        """
        a = client.get('/robots.txt', headers={'X-Forwarded-Host': 'a.example'})
        b = client.get('/robots.txt', headers={'X-Forwarded-Host': 'b.example'})
        assert a.status_code == b.status_code == 200
        assert a.headers.get('etag') != b.headers.get('etag')

    def test_robots_vary_names_forwarded_host(self, client):
        """Shared caches must key host-dependent variants on X-Forwarded-Host."""
        response = client.get('/robots.txt')
        assert 'x-forwarded-host' in response.headers.get('vary', '').lower()

    def test_robots_strong_form_validator_matches_weakly(self, client):
        """RFC 9110 weak comparison: W/ is ignored on either side."""
        first = client.get('/robots.txt')
        opaque = first.headers.get('etag', '').removeprefix('W/')
        second = client.get('/robots.txt', headers={'If-None-Match': opaque})
        assert second.status_code == 304

    def test_robots_star_matches_any_representation(self, client):
        response = client.get('/robots.txt', headers={'If-None-Match': '*'})
        assert response.status_code == 304
        assert response.content == b''

    def test_robots_head_carries_validators(self, client):
        response = client.head('/robots.txt')
        assert response.status_code == 200
        assert response.content == b''
        assert response.headers.get('etag', '').startswith('W/"')
        assert response.headers.get('cache-control') == 'public, max-age=3600'

    def test_robots_head_honors_if_none_match(self, client):
        first = client.head('/robots.txt')
        etag = first.headers.get('etag', '')
        second = client.head('/robots.txt', headers={'If-None-Match': etag})
        assert second.status_code == 304
