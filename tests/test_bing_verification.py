"""Bing ownership file: exact public bytes at the root, without exposing other files."""
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET

from test_v17 import Client
import server


class BingVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.ScholarHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=3)

    def test_original_file_is_public_at_the_exact_root_url_without_redirect(self):
        self.assertEqual(server.BING_VERIFICATION_PATH, '/BingSiteAuth.xml')
        expected = (server.ROOT / server.BING_VERIFICATION_FILE).read_bytes()
        root = ET.fromstring(expected)
        self.assertEqual(root.tag, 'users')
        self.assertTrue(root.findtext('user', '').strip())
        status, text, headers = Client(self.base).get(server.BING_VERIFICATION_PATH, follow=False)
        self.assertEqual(status, 200)
        self.assertEqual(text.encode('utf-8'), expected)
        self.assertEqual(headers.get('Content-Length'), str(len(expected)))
        self.assertEqual(headers.get('Content-Type'), 'application/xml; charset=utf-8')
        self.assertIsNone(headers.get('Location'))

    def test_head_and_get_do_not_need_a_database_even_with_a_session_cookie(self):
        client = Client(self.base)
        expected = (server.ROOT / server.BING_VERIFICATION_FILE).read_bytes()
        headers = {'Cookie': f'{server.SESSION_COOKIE}=invalid-test-session'}
        with mock.patch.object(server, 'db', side_effect=AssertionError('No database needed')):
            status, data, response = client.request(server.BING_VERIFICATION_PATH, method='HEAD', headers=headers, follow=False)
            self.assertEqual(status, 200)
            self.assertEqual(data, '')
            self.assertEqual(response.get('Content-Length'), str(len(expected)))
            status, data, _ = client.request(server.BING_VERIFICATION_PATH + '?check=1', headers=headers, follow=False)
            self.assertEqual(status, 200)
            self.assertEqual(data.encode('utf-8'), expected)

    def test_missing_file_is_404_and_other_repository_files_stay_private(self):
        client = Client(self.base)
        with tempfile.TemporaryDirectory(prefix='70scholar-no-bing-verification-') as directory, \
             mock.patch.object(server, 'ROOT', Path(directory)):
            for method in ('GET', 'HEAD'):
                status, _, _ = client.request(server.BING_VERIFICATION_PATH, method=method, follow=False)
                self.assertEqual(status, 404)
        for path in ('/server.py', '/README.md', '/BingSiteAuth-copy.xml'):
            status, _, headers = client.get(path, follow=False)
            self.assertEqual(status, 303)
            self.assertTrue(headers.get('Location', '').startswith('/login'))


if __name__ == '__main__':
    unittest.main()
