"""Exercise v28 in Chromium against an isolated local SQLite instance only."""
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
for key in ('DATABASE_URL','EMAIL_PROVIDER','BREVO_API_KEY','BREVO_FROM','BIRD_API_KEY','SMTP_HOST',
            'GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_SIGNIN_ENABLED','GOOGLE_SIGNIN_TEST_EMAILS',
            'SUPABASE_URL','SUPABASE_SECRET_KEY','SUPABASE_STORAGE_BUCKET','RENDER','APP_BASE_URL','RENDER_EXTERNAL_URL'):
    os.environ.pop(key,None)
os.environ['ADMIN_PASSWORD']='TestOwnerPassword123!'
import server

with tempfile.TemporaryDirectory(prefix='70scholar-v28-browser-') as directory:
    server.DB_PATH=Path(directory)/'browser.sqlite3'
    server.UPLOAD_DIR=Path(directory)/'uploads'
    server.CLOUD_STORAGE=None
    server.init_db()
    deadline=(datetime.now(timezone.utc).date()+timedelta(days=4)).isoformat()
    with server.db() as conn:
        for kind,title in [('Scholarship','V28 Browser Scholarship'),('Competition','V28 Browser Physics Competition')]:
            conn.execute('''INSERT INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(kind,title,'Example organiser','Rwanda','Secondary school',deadline,
                'https://example.org/test','Synthetic browser test listing.','physics, browser','Test',server.now_iso()))
    httpd=ThreadingHTTPServer(('127.0.0.1',0),server.ScholarHandler)
    thread=threading.Thread(target=httpd.serve_forever,daemon=True);thread.start()
    try:
        env=os.environ.copy()
        env['SCHOLAR_BROWSER_TEST_URL']=f'http://127.0.0.1:{httpd.server_address[1]}'
        subprocess.run(['node',str(ROOT/'tests'/'test_v28_growth_browser.cjs')],cwd=ROOT,env=env,check=True,timeout=180)
    finally:
        httpd.shutdown();httpd.server_close();thread.join(timeout=3)
