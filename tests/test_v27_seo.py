"""Public crawl/indexing regressions; only disposable databases and local HTTP."""
from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import server
from test_v17 import Client


class SearchBaseTests(unittest.TestCase):
    def test_only_usable_site_roots_are_allowed(self):
        valid = ['https://seven0scholar-7cjc.onrender.com', 'https://school.example.org:443']
        invalid = ['', 'http://school.example.org', 'https://localhost:443',
                   'https://user:pass@school.example.org', 'https://school.example.org/path',
                   'https://school.example.org?tracking=1', 'https://school.example.org#x',
                   'https://school.example.org\nSitemap: https://attacker.invalid',
                   'https://school.example.org\\attacker.invalid', 'https://school.example.org:bad']
        with mock.patch.dict(os.environ, {'RENDER': 'true'}):
            for value in valid:
                with self.subTest(value=value), mock.patch.object(server, 'APP_BASE_URL', value):
                    self.assertEqual(server.search_site_base_url(), value)
            for value in invalid:
                with self.subTest(value=value), mock.patch.object(server, 'APP_BASE_URL', value):
                    self.assertEqual(server.search_site_base_url(), '')
        with mock.patch.dict(os.environ, {'RENDER': ''}), \
             mock.patch.object(server, 'APP_BASE_URL', 'http://127.0.0.1:12345'):
            self.assertEqual(server.search_site_base_url(), 'http://127.0.0.1:12345')


class SearchHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.ScholarHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True); cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.thread.join(timeout=3)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='70scholar-v27-search-'); self.addCleanup(self.tmp.cleanup)
        pg_url = os.environ.get('SCHOLAR70_TEST_DATABASE_URL', '')
        if pg_url and (urlparse(pg_url).hostname or '').lower() not in ('127.0.0.1', 'localhost', '::1'):
            raise RuntimeError('Only disposable local PostgreSQL is permitted.')
        values = {'DB_PATH': Path(self.tmp.name) / 'test.sqlite3', 'UPLOAD_DIR': Path(self.tmp.name) / 'uploads',
                  'DATABASE_URL': pg_url, 'CLOUD_STORAGE': None, 'EMAIL_ENABLED': False,
                  'EMAIL_PROVIDER': '', 'BIRD_API_KEY': '', 'SMTP_HOST': '',
                  'APP_BASE_URL': 'https://seven0scholar-7cjc.onrender.com'}
        for name, value in values.items():
            p = mock.patch.object(server, name, value); p.start(); self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ, {'ADMIN_PASSWORD': 'TestOwnerPassword123!', 'RENDER': ''})
        p.start(); self.addCleanup(p.stop)
        server.init_db(); self.client = Client(self.base)

    def test_absolute_robots_sitemap_urls_use_configured_base_not_host(self):
        headers = {'Host': 'attacker.invalid', 'User-Agent': 'Googlebot'}
        status, robots, rheaders = self.client.request('/robots.txt', headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(rheaders['Content-Type'].startswith('text/plain'))
        self.assertEqual(robots, 'User-agent: *\nAllow: /\nSitemap: https://seven0scholar-7cjc.onrender.com/sitemap.xml\n')
        self.assertNotIn('attacker.invalid', robots)
        status, body, sheaders = self.client.request('/sitemap.xml', headers=headers)
        self.assertEqual(status, 200)
        self.assertTrue(sheaders['Content-Type'].startswith('application/xml'))
        locs = [el.text for el in ET.fromstring(body).findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        self.assertEqual(locs, ['https://seven0scholar-7cjc.onrender.com/',
                                'https://seven0scholar-7cjc.onrender.com/signup',
                                'https://seven0scholar-7cjc.onrender.com/login',
                                'https://seven0scholar-7cjc.onrender.com/guides',
                                'https://seven0scholar-7cjc.onrender.com/guides/scholarships',
                                'https://seven0scholar-7cjc.onrender.com/guides/competitions',
                                'https://seven0scholar-7cjc.onrender.com/guides/applications',
                                'https://seven0scholar-7cjc.onrender.com/trust'])
        self.assertNotIn('attacker.invalid', body)
        for path, expected_type, expected_body in [('/robots.txt', 'text/plain', robots),
                                                   ('/sitemap.xml', 'application/xml', body)]:
            status, head_body, meta = self.client.request(path, method='HEAD', headers=headers)
            self.assertEqual(status, 200); self.assertEqual(head_body, '')
            self.assertTrue(meta['Content-Type'].startswith(expected_type))
            self.assertEqual(int(meta['Content-Length']), len(expected_body.encode()))

    def test_homepage_is_public_no_noindex_and_protected_routes_remain_gated(self):
        status, html, headers = self.client.request('/', headers={'User-Agent': 'Googlebot'})
        self.assertEqual(status, 200)
        self.assertIsNone(headers.get('X-Robots-Tag'))
        self.assertNotRegex(html.lower(), r'<meta[^>]+(?:name=[\'\"](?:robots|googlebot)[\'\"])[^>]+noindex')
        self.assertNotIn('noindex', html.lower())
        self.assertIn('70Scholar', html)
        for path in ('/competitions', '/opportunities', '/programs', '/admin'):
            status, _, headers = self.client.get(path, follow=False)
            self.assertEqual(status, 303)
            self.assertTrue(headers.get('Location', '').startswith('/login'))

    def test_invalid_render_base_omits_sitemap_advertisement_and_fails_closed(self):
        # These two endpoints must not consult a client-controlled Host when configuration is bad.
        with mock.patch.dict(os.environ, {'RENDER': 'true'}), \
             mock.patch.object(server, 'APP_BASE_URL', 'http://localhost:8080'):
            status, robots, _ = self.client.request('/robots.txt', headers={'Host': 'attacker.invalid'})
            self.assertEqual(status, 200); self.assertEqual(robots, 'User-agent: *\nAllow: /\n')
            status, body, headers = self.client.request('/sitemap.xml', headers={'Host': 'attacker.invalid'})
            self.assertEqual(status, 503); self.assertTrue(headers['Content-Type'].startswith('text/plain'))
            self.assertNotIn('attacker.invalid', body)
            status, body, headers = self.client.request('/sitemap.xml', method='HEAD', headers={'Host': 'attacker.invalid'})
            self.assertEqual(status, 503); self.assertEqual(body, '')


if __name__ == '__main__':
    unittest.main()
