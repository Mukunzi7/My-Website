"""Railway deployment safeguards, using mocks and disposable paths only.

These tests never contact Railway, Supabase, a real database or an email provider.
"""
from pathlib import Path
import os
import tempfile
import unittest
from unittest import mock

import private_storage
import server


class RailwaySafetyTests(unittest.TestCase):
    def test_railway_detection_uses_injected_runtime_markers(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(server.is_railway_deployment())
        for key in ('RAILWAY_ENVIRONMENT_ID', 'RAILWAY_PROJECT_ID',
                    'RAILWAY_SERVICE_ID', 'RAILWAY_DEPLOYMENT_ID'):
            with self.subTest(key=key), mock.patch.dict(os.environ, {key: 'test-id'}, clear=True):
                self.assertTrue(server.is_railway_deployment())
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': '  '}, clear=True):
            self.assertFalse(server.is_railway_deployment())

    def test_railway_refuses_missing_database_before_touching_any_data(self):
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org'}
        with tempfile.TemporaryDirectory(prefix='70scholar-railway-') as tmp, \
             mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='', APP_BASE_URL=env['APP_BASE_URL'],
                                 DB_PATH=Path(tmp) / 'app.db', UPLOAD_DIR=Path(tmp) / 'uploads'), \
             mock.patch.object(server, 'configure_cloud_storage') as storage, \
             mock.patch.object(server, 'init_db') as init, \
             mock.patch.object(server, 'ThreadingHTTPServer') as httpd:
            with self.assertRaisesRegex(RuntimeError, 'DATABASE_URL'):
                server.main()
            storage.assert_not_called()
            init.assert_not_called()
            httpd.assert_not_called()
            self.assertFalse((Path(tmp) / 'app.db').exists())
            self.assertFalse((Path(tmp) / 'uploads').exists())

    def test_direct_database_initialization_also_refuses_railway_sqlite(self):
        with tempfile.TemporaryDirectory(prefix='70scholar-railway-') as tmp, \
             mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='', DB_PATH=Path(tmp) / 'app.db',
                                 UPLOAD_DIR=Path(tmp) / 'uploads'):
            with self.assertRaisesRegex(RuntimeError, 'DATABASE_URL'):
                server.init_db()
            self.assertFalse((Path(tmp) / 'app.db').exists())
            self.assertFalse((Path(tmp) / 'uploads').exists())

    def test_railway_requires_explicit_public_https_site_root(self):
        cases = (
            ('', 'http://0.0.0.0:10000'),
            ('http://site.example.org', 'http://site.example.org'),
            ('https://localhost', 'https://localhost'),
            ('https://site.example.org/login', 'https://site.example.org/login'),
            ('https://site.example.org/?q=1', 'https://site.example.org/?q=1'),
            ('https://user@site.example.org', 'https://user@site.example.org'),
        )
        for configured, effective in cases:
            with self.subTest(configured=configured), \
                 mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id',
                                              'APP_BASE_URL': configured}, clear=True), \
                 mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                     APP_BASE_URL=effective):
                with self.assertRaisesRegex(RuntimeError, 'APP_BASE_URL'):
                    server.validate_railway_deployment()
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id',
                                         'APP_BASE_URL': 'https://site.example.org/'}, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                 APP_BASE_URL='https://site.example.org'):
            server.validate_railway_deployment()

    def test_local_and_render_behavior_are_not_redefined_by_railway_guard(self):
        for env in ({}, {'RENDER': 'true'}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.multiple(server, DATABASE_URL='', APP_BASE_URL='http://localhost:8080'):
                server.validate_railway_deployment()

    def test_railway_requires_complete_private_storage_and_verifies_it(self):
        database = 'postgresql://example.invalid/test'
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.object(server, 'DATABASE_URL', database):
            with self.assertRaisesRegex(RuntimeError, 'private Supabase Storage'):
                server.configure_cloud_storage()
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'SUPABASE_URL': 'https://project123.supabase.co'}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(server, 'DATABASE_URL', database):
            with self.assertRaisesRegex(RuntimeError, 'incomplete'):
                server.configure_cloud_storage()
        env.update(SUPABASE_SECRET_KEY='dummy-test-key', SUPABASE_STORAGE_BUCKET='private-test')
        fake = mock.Mock()
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.object(server, 'DATABASE_URL', database), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake) as constructor:
            self.assertIs(server.configure_cloud_storage(), fake)
            constructor.assert_called_once_with('https://project123.supabase.co', 'dummy-test-key', 'private-test')
            fake.verify_private.assert_called_once_with()
            fake.verify_private.side_effect = private_storage.StorageError('not private')
            with self.assertRaises(private_storage.StorageError):
                server.configure_cloud_storage()

    def test_storage_failure_stops_before_database_initialization(self):
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org',
               'SUPABASE_URL': 'https://project123.supabase.co',
               'SUPABASE_SECRET_KEY': 'dummy-test-key', 'SUPABASE_STORAGE_BUCKET': 'private-test'}
        fake = mock.Mock()
        fake.verify_private.side_effect = private_storage.StorageError('not private')
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                 APP_BASE_URL=env['APP_BASE_URL'], CLOUD_STORAGE=None), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake), \
             mock.patch.object(server, 'init_db') as init, \
             mock.patch.object(server, 'ThreadingHTTPServer') as httpd:
            with self.assertRaises(private_storage.StorageError):
                server.main()
            init.assert_not_called()
            httpd.assert_not_called()

    def test_railway_auth_and_search_urls_fail_closed_without_https(self):
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.object(server, 'APP_BASE_URL', 'http://localhost:8080'):
            with self.assertRaisesRegex(RuntimeError, 'APP_BASE_URL'):
                server.require_valid_email_link_base()
            self.assertEqual(server.search_site_base_url(), '')
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.object(server, 'APP_BASE_URL', 'https://site.example.org'):
            server.require_valid_email_link_base()
            self.assertEqual(server.search_site_base_url(), 'https://site.example.org')

    def test_railway_email_panel_warns_about_free_plan_smtp_without_leaking_secrets(self):
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.multiple(server, EMAIL_PROVIDER='smtp', SMTP_HOST='smtp.example.org',
                                 SMTP_FROM='private-sender@example.org', SMTP_PORT=587,
                                 APP_BASE_URL='https://site.example.org'):
            diag = server.email_setup_diagnostics()
            self.assertTrue(diag['railway_smtp_restricted'])
            panel = server.render_email_setup_panel('synthetic-csrf')
            self.assertIn('Railway', panel)
            self.assertIn('SMTP', panel)
            self.assertNotIn('private-sender@example.org', panel)

    def test_fully_valid_start_verifies_bucket_before_database_and_serving(self):
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org',
               'SUPABASE_URL': 'https://project123.supabase.co',
               'SUPABASE_SECRET_KEY': 'dummy-test-key', 'SUPABASE_STORAGE_BUCKET': 'private-test'}
        order = []
        fake = mock.Mock()
        fake.verify_private.side_effect = lambda: order.append('bucket')
        httpd = mock.Mock()
        httpd.serve_forever.side_effect = lambda: order.append('serve')
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                 APP_BASE_URL=env['APP_BASE_URL'], CLOUD_STORAGE=None), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake), \
             mock.patch.object(server, 'init_db', side_effect=lambda: order.append('database')), \
             mock.patch.object(server.threading, 'Thread') as thread, \
             mock.patch.object(server, 'ThreadingHTTPServer', return_value=httpd):
            server.main()
            self.assertEqual(order, ['bucket', 'database', 'serve'])
            self.assertEqual(thread.call_count, 2)
            self.assertIs(server.CLOUD_STORAGE, fake)


if __name__ == '__main__':
    unittest.main()
