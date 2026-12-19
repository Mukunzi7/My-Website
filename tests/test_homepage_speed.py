"""Homepage connection reuse without changing public content or private data.

Tests use disposable SQLite or loopback PostgreSQL, never production data.
"""
from pathlib import Path
import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlparse

import server


class HomepageSpeedTests(unittest.TestCase):
    def setUp(self):
        if server.DATABASE_URL and (urlparse(server.DATABASE_URL).hostname or '').lower() not in ('127.0.0.1', 'localhost', '::1'):
            raise RuntimeError('Homepage tests require a disposable loopback database.')
        self.tmp = tempfile.TemporaryDirectory(prefix='70scholar-home-speed-')
        self.addCleanup(self.tmp.cleanup)
        for name, value in [('DB_PATH', Path(self.tmp.name) / 'test.sqlite3'),
                            ('UPLOAD_DIR', Path(self.tmp.name) / 'uploads'),
                            ('CLOUD_STORAGE', None), ('EMAIL_ENABLED', False)]:
            patch = mock.patch.object(server, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        with mock.patch.dict(os.environ, {'ADMIN_PASSWORD': 'TestOwnerPassword123!', 'RENDER': ''}):
            server.init_db()
        salt, hashed = server.hash_password('SyntheticStudentPassword123!')
        with server.db() as conn:
            self.uid = conn.execute('INSERT INTO users(name,email,password_hash,salt,created_at) VALUES(?,?,?,?,?)',
                ('Jane Example', 'jane-speed-test@example.test', hashed, salt, server.now_iso())).lastrowid
            project = conn.execute('''INSERT INTO projects(user_id,title,category,summary,details,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?)''', (self.uid, 'Synthetic public project', 'Education',
                'A synthetic project', 'Synthetic local content', 'public', server.now_iso(), server.now_iso())).lastrowid
            for amount, status in [(123.50, 'paid_confirmed'), (999.0, 'payment_pending')]:
                conn.execute('''INSERT INTO pledges(project_id,user_id,name,email,amount,status,created_at)
                    VALUES(?,?,?,?,?,?,?)''', (project, self.uid, 'Synthetic Student',
                    'synthetic@example.test', amount, status, server.now_iso()))
            conn.execute('''INSERT INTO success_stories(id,story,created_at,created_by,consent_attested,verified_attested)
                VALUES(?,?,?,?,1,1)''', ('synthetic-story',
                'Jane Example found useful resources while preparing an application.', server.now_iso(), self.uid))
            self.opportunities = conn.execute('SELECT COUNT(*) AS n FROM opportunities').fetchone()['n']
            self.photos = conn.execute('SELECT COUNT(*) AS n FROM slideshow_photos').fetchone()['n']

    def counts(self):
        with server.db() as conn:
            return {table: conn.execute('SELECT COUNT(*) AS n FROM ' + table).fetchone()['n']
                    for table in ('users', 'projects', 'pledges', 'opportunities', 'success_stories', 'slideshow_photos')}

    def test_single_home_connection_preserves_content_privacy_and_records(self):
        before = self.counts()
        with mock.patch.object(server, 'db', wraps=server.db) as opened:
            home = server.render_home(None)
        self.assertEqual(opened.call_count, 1, 'The homepage should use one database connection.')
        self.assertEqual(self.counts(), before, 'Rendering must not change stored records.')
        self.assertIn(f'<strong>{self.opportunities}</strong><span>opportunities and competitions listed</span>', home)
        self.assertIn('<strong>1</strong><span>student projects published</span>', home)
        self.assertIn('<strong>$123.50</strong><span>owner-confirmed support</span>', home)
        self.assertNotIn('$1,122.50', home, 'Pending support must not be counted.')
        self.assertIn('found useful resources while preparing an application.', home)
        self.assertNotIn('Jane Example found', home, 'The registered name must remain redacted.')
        self.assertNotIn('jane-speed-test@example.test', home)
        self.assertGreater(self.photos, 0)
        self.assertIn('id="slideshow"', home)

    def test_empty_slideshow_stays_hidden_and_standalone_stories_still_work(self):
        with server.db() as conn:
            conn.execute('DELETE FROM slideshow_photos')
        self.assertNotIn('id="slideshow"', server.render_home(None))
        self.assertEqual(server.render_slideshow(), '')
        trust_stories = server.render_public_stories()
        self.assertIn('found useful resources while preparing an application.', trust_stories)
        self.assertNotIn('Jane Example found', trust_stories)


if __name__ == '__main__':
    unittest.main()
