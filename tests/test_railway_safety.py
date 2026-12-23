"""Railway deployment safeguards, using mocks and disposable paths only.

These tests never contact Railway, Supabase, a production database or an email provider.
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
                                         'APP_BASE_URL': 'https://site.example.org/',
                                         'BACKGROUND_WORKERS_ENABLED': 'true'}, clear=True), \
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
               'BACKGROUND_WORKERS_ENABLED': 'true',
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
               'BACKGROUND_WORKERS_ENABLED': 'true',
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
             mock.patch.object(server, 'verify_existing_railway_database', side_effect=lambda: order.append('preflight')), \
             mock.patch.object(server, 'init_db', side_effect=lambda: order.append('database')), \
             mock.patch.object(server.threading, 'Thread') as thread, \
             mock.patch.object(server, 'ThreadingHTTPServer', return_value=httpd):
            server.main()
            self.assertEqual(order, ['bucket', 'preflight', 'database', 'serve'])
            self.assertEqual(thread.call_count, 2)
            self.assertIs(server.CLOUD_STORAGE, fake)


    def test_railway_requires_explicit_worker_setting_before_any_data_access(self):
        for value in (None, '', 'yes', '1', 'invalid'):
            env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org'}
            if value is not None:
                env['BACKGROUND_WORKERS_ENABLED'] = value
            with self.subTest(value=value), mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                     APP_BASE_URL=env['APP_BASE_URL']), \
                 mock.patch.object(server, 'configure_cloud_storage') as storage, \
                 mock.patch.object(server, 'init_db') as init, \
                 mock.patch.object(server, 'ThreadingHTTPServer') as httpd:
                with self.assertRaisesRegex(RuntimeError, 'BACKGROUND_WORKERS_ENABLED'):
                    server.main()
                storage.assert_not_called(); init.assert_not_called(); httpd.assert_not_called()

    def test_workers_disabled_during_handover_but_http_still_starts(self):
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org',
               'BACKGROUND_WORKERS_ENABLED': 'false', 'SUPABASE_URL': 'https://project123.supabase.co',
               'SUPABASE_SECRET_KEY': 'dummy-test-key', 'SUPABASE_STORAGE_BUCKET': 'private-test'}
        fake, httpd = mock.Mock(), mock.Mock()
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                 APP_BASE_URL=env['APP_BASE_URL'], CLOUD_STORAGE=None), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake), \
             mock.patch.object(server, 'verify_existing_railway_database') as preflight, \
             mock.patch.object(server, 'init_db') as init, \
             mock.patch.object(server.threading, 'Thread') as thread, \
             mock.patch.object(server, 'ThreadingHTTPServer', return_value=httpd):
            server.main()
            fake.verify_private.assert_called_once_with()
            preflight.assert_called_once_with()
            init.assert_called_once_with()
            thread.assert_not_called()
            httpd.serve_forever.assert_called_once_with()

    def test_render_and_local_background_defaults_do_not_change(self):
        for env in ({}, {'RENDER': 'true'}, {'RENDER': 'true', 'BACKGROUND_WORKERS_ENABLED': 'false'}):
            with self.subTest(env=env), mock.patch.dict(os.environ, env, clear=True):
                self.assertTrue(server.background_workers_enabled())

    def test_railway_worker_setting_accepts_explicit_true_and_false(self):
        for value, expected in (('true', True), ('TRUE', True), (' false ', False)):
            with self.subTest(value=value), \
                 mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id',
                                              'BACKGROUND_WORKERS_ENABLED': value}, clear=True):
                self.assertEqual(server.background_workers_enabled(), expected)


    def test_railway_cookies_are_secure_even_without_forwarded_header(self):
        handler = object.__new__(server.ScholarHandler)
        handler.headers = {}
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True):
            self.assertIn('; Secure', handler.google_cookie('synthetic-token'))
            self.assertTrue(server.require_secure_cookie(handler.headers))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(server.require_secure_cookie({}))
            self.assertTrue(server.require_secure_cookie({'X-Forwarded-Proto': 'https'}))
        with mock.patch.dict(os.environ, {'RENDER': 'true'}, clear=True):
            self.assertTrue(server.require_secure_cookie({}))

    def test_missing_existing_live_data_prevents_database_initialization(self):
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org',
               'BACKGROUND_WORKERS_ENABLED': 'false', 'SUPABASE_URL': 'https://project123.supabase.co',
               'SUPABASE_SECRET_KEY': 'dummy-test-key', 'SUPABASE_STORAGE_BUCKET': 'private-test'}
        fake_bucket, fake_connection = mock.Mock(), mock.MagicMock()
        conn = fake_connection.__enter__.return_value
        # The transaction is read-only; a missing app table must abort before init_db.
        conn.execute.return_value.fetchone.return_value = {'users': True, 'opportunities': True,
            'slideshow_photos': False, 'cloud_object_links': True, 'storage_cleanup_queue': True}
        with mock.patch.dict(os.environ, env, clear=True), \
             mock.patch.multiple(server, DATABASE_URL='postgresql://example.invalid/test',
                                 APP_BASE_URL=env['APP_BASE_URL'], CLOUD_STORAGE=None), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake_bucket), \
             mock.patch.object(server.pg_compat, '_connect', return_value=fake_connection), \
             mock.patch.object(server, 'init_db') as init, \
             mock.patch.object(server, 'ThreadingHTTPServer') as httpd:
            with self.assertRaisesRegex(RuntimeError, 'existing 70Scholar database'):
                server.main()
            init.assert_not_called(); httpd.assert_not_called()
            sql = [call.args[0].lstrip().upper() for call in conn.execute.call_args_list]
            self.assertTrue(sql[0].startswith('SET TRANSACTION READ ONLY'))
            self.assertTrue(all(q.startswith(('SELECT', 'SET TRANSACTION READ ONLY')) for q in sql))

    def test_missing_owner_in_existing_database_stops_before_initialization(self):
        fake_connection = mock.MagicMock()
        conn = fake_connection.__enter__.return_value
        tables = {'users': True, 'opportunities': True, 'slideshow_photos': True,
                  'cloud_object_links': True, 'storage_cleanup_queue': True}
        conn.execute.side_effect = [mock.Mock(), mock.Mock(**{'fetchone.return_value': tables}),
                                    mock.Mock(**{'fetchone.return_value': {'owner_exists': False}})]
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.object(server, 'DATABASE_URL', 'postgresql://example.invalid/test'), \
             mock.patch.object(server.pg_compat, '_connect', return_value=fake_connection):
            with self.assertRaisesRegex(RuntimeError, 'existing 70Scholar database'):
                server.verify_existing_railway_database()

    @unittest.skipUnless(os.environ.get('SCHOLAR70_TEST_DATABASE_URL'), 'Disposable PostgreSQL not configured')
    def test_railway_rejects_empty_disposable_postgres_without_creating_schema(self):
        from urllib.parse import urlparse
        from uuid import uuid4
        pg_url = os.environ['SCHOLAR70_TEST_DATABASE_URL']
        if (urlparse(pg_url).hostname or '').lower() not in ('127.0.0.1', 'localhost', '::1'):
            raise RuntimeError('Railway integration tests must never use a non-local database.')
        schema = 'empty_railway_' + uuid4().hex[:16]
        with mock.patch.dict(os.environ, {'RAILWAY_ENVIRONMENT_ID': 'test-id'}, clear=True), \
             mock.patch.multiple(server, DATABASE_URL=pg_url, PG_SCHEMA=schema):
            with self.assertRaisesRegex(RuntimeError, 'existing 70Scholar database'):
                server.verify_existing_railway_database()
            with server.pg_compat._connect(pg_url) as conn:
                self.assertFalse(conn.execute('SELECT to_regnamespace(%s) IS NOT NULL AS exists',
                                              (schema,)).fetchone()['exists'])

    @unittest.skipUnless(os.environ.get('SCHOLAR70_TEST_DATABASE_URL'), 'Disposable PostgreSQL not configured')
    def test_railway_boot_with_real_disposable_postgres_and_fake_private_storage(self):
        from urllib.parse import urlparse
        pg_url = os.environ['SCHOLAR70_TEST_DATABASE_URL']
        if (urlparse(pg_url).hostname or '').lower() not in ('127.0.0.1', 'localhost', '::1'):
            raise RuntimeError('Railway integration tests must never use a non-local database.')
        env = {'RAILWAY_ENVIRONMENT_ID': 'test-id', 'APP_BASE_URL': 'https://site.example.org',
               'BACKGROUND_WORKERS_ENABLED': 'false', 'SUPABASE_URL': 'https://project123.supabase.co',
               'SUPABASE_SECRET_KEY': 'dummy-test-key', 'SUPABASE_STORAGE_BUCKET': 'private-test',
               'ADMIN_PASSWORD': 'TestOwnerPassword123!'}
        fake, httpd = mock.Mock(), mock.Mock()
        with tempfile.TemporaryDirectory(prefix='70scholar-railway-pg-') as tmp, \
             mock.patch.multiple(server, DATABASE_URL=pg_url, APP_BASE_URL=env['APP_BASE_URL'],
                                 DB_PATH=Path(tmp) / 'unused.sqlite3', UPLOAD_DIR=Path(tmp) / 'uploads',
                                 CLOUD_STORAGE=None, PG_SCHEMA='railway_live_smoke'), \
             mock.patch.object(private_storage, 'PrivateBucket', return_value=fake), \
             mock.patch.object(server.threading, 'Thread') as thread, \
             mock.patch.object(server, 'ThreadingHTTPServer', return_value=httpd):
            # Seed a synthetic, disposable existing database with non-hosted
            # initialization, then exercise Railway's read-only preflight and startup.
            with mock.patch.dict(os.environ, {'ADMIN_PASSWORD': env['ADMIN_PASSWORD']}, clear=True):
                server.init_db()
            with mock.patch.dict(os.environ, env, clear=True):
                server.main()
                fake.verify_private.assert_called_once_with()
                thread.assert_not_called()
                httpd.serve_forever.assert_called_once_with()
                with server.db() as conn:
                    self.assertGreaterEqual(conn.execute('SELECT COUNT(*) AS n FROM users').fetchone()['n'], 1)
                    self.assertGreater(conn.execute('SELECT COUNT(*) AS n FROM opportunities').fetchone()['n'], 0)
                self.assertFalse((Path(tmp) / 'unused.sqlite3').exists())


if __name__ == '__main__':
    unittest.main()
