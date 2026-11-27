"""Exercise v29 UI only against disposable local SQLite and fake Google replies."""
import base64
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for key in ('DATABASE_URL', 'EMAIL_PROVIDER', 'BREVO_API_KEY', 'BREVO_FROM', 'BIRD_API_KEY',
            'SMTP_HOST', 'SUPABASE_URL', 'SUPABASE_SECRET_KEY', 'SUPABASE_STORAGE_BUCKET',
            'GOOGLE_CLIENT_ID', 'GOOGLE_CLIENT_SECRET', 'GOOGLE_SIGNIN_ENABLED',
            'GOOGLE_SIGNIN_TEST_EMAILS', 'RENDER', 'APP_BASE_URL', 'RENDER_EXTERNAL_URL'):
    os.environ.pop(key, None)
os.environ['ADMIN_PASSWORD'] = 'TestOwnerPassword123!'
import server
import google_oauth

with tempfile.TemporaryDirectory(prefix='70scholar-v29-browser-') as directory:
    server.DB_PATH = Path(directory) / 'browser.sqlite3'
    server.UPLOAD_DIR = Path(directory) / 'uploads'
    server.CLOUD_STORAGE = None
    server.APP_BASE_URL = 'https://70scholar.example.com'
    server.GOOGLE_CLIENT_ID = '123456789-browser.apps.googleusercontent.com'
    server.GOOGLE_CLIENT_SECRET = 'fake-local-browser-secret'
    server.GOOGLE_SIGNIN_ENABLED = True
    server.GOOGLE_SIGNIN_TEST_EMAILS = ''
    server.init_db()
    salt, hashed = server.hash_password('StudentPass123!')
    png = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')
    with server.db() as conn:
        uid = conn.execute('''INSERT INTO users(name,email,password_hash,salt,phone,role,account_type,
            career,education_level,admin_approved,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            ('Maya Browser Learner', 'browser-learner@example.test', hashed, salt, '+250 788 555 555',
             'student', 'Student', 'Physics', 'Secondary', 1, server.now_iso())).lastrowid
        path = f'/uploads/profiles/user-{uid}-abcdef123456.png'
        conn.execute('UPDATE users SET profile_photo_url=? WHERE id=?', (path, uid))
        conn.execute('INSERT INTO media_objects(storage_key,owner_id,project_id,mime,data,created_at) VALUES(?,?,NULL,?,?,?)',
                     ('profiles/' + path.rsplit('/',1)[-1], uid, 'image/png', png, server.now_iso()))

    def fake_google(code, verifier, nonce, **kwargs):
        if code == 'browser-owner-code':
            return {'subject':'browser-owner-sub', 'email':server.OWNER_ADMIN_EMAIL, 'name':'Owner'}
        if code == 'browser-student-code':
            return {'subject':'browser-google-student-sub', 'email':'google-browser@example.test', 'name':'Google Browser Student'}
        raise google_oauth.GoogleSignInError('Unknown synthetic test code')

    google_oauth.exchange_and_verify = fake_google
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.ScholarHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        env = os.environ.copy()
        env['SCHOLAR_BROWSER_TEST_URL'] = f'http://127.0.0.1:{httpd.server_address[1]}'
        env['SCHOLAR_BROWSER_USER_ID'] = str(uid)
        subprocess.run(['node', str(ROOT / 'tests' / 'test_v29_users_exams_browser.cjs')],
                       cwd=ROOT, env=env, check=True, timeout=180)
    finally:
        httpd.shutdown(); httpd.server_close(); thread.join(timeout=3)
