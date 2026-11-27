"""Owner-only user profiles and official exam link regressions.

Every test uses a disposable database and loopback HTTP server.
"""
from pathlib import Path
import base64
import json
import os
import re
import tempfile
import threading
import unittest
from unittest import mock
from http.server import ThreadingHTTPServer
from urllib.parse import urlparse

from test_v17 import Client
import server


class UsersAndExamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.ScholarHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.thread.join(timeout=3)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='70scholar-v29-users-')
        self.addCleanup(self.tmp.cleanup)
        for name, value in [('DB_PATH', Path(self.tmp.name)/'test.sqlite3'),
                            ('UPLOAD_DIR', Path(self.tmp.name)/'uploads'),
                            ('EMAIL_ENABLED', False)]:
            patch = mock.patch.object(server, name, value); patch.start(); self.addCleanup(patch.stop)
        with mock.patch.dict(os.environ, {'ADMIN_PASSWORD':'TestOwnerPassword123!'}):
            server.init_db()
        self.owner = Client(self.base)
        self.assertEqual(self.owner.post('/login', {'email':server.OWNER_ADMIN_EMAIL,'password':'TestOwnerPassword123!'})[0], 200)
        self.owner_csrf = self.owner.csrf('/admin')
        self.student = Client(self.base)
        self.assertEqual(self.student.post('/signup', {'name':'Test Learner','email':'learner-v29@example.test',
            'phone':'+250 788 555 555','password':'StudentPass123!', 'career':'Physics', 'education_level':'Secondary'})[0],200)
        with server.db() as db:
            self.student_id = db.execute('SELECT id FROM users WHERE email=?', ('learner-v29@example.test',)).fetchone()['id']
        self.assertEqual(self.owner.post('/admin/user/action', {'csrf':self.owner_csrf,'user_id':self.student_id,'action':'grant'})[0],200)
        self.assertEqual(self.student.post('/login', {'email':'learner-v29@example.test','password':'StudentPass123!'})[0],200)
        self.student_csrf = self.student.csrf()

    def test_owner_only_directory_and_private_profile(self):
        guest = Client(self.base)
        for path in ('/admin/users', f'/admin/user?id={self.student_id}'):
            self.assertEqual(guest.get(path, follow=False)[0],303)
            self.assertEqual(self.student.get(path, follow=False)[0],403)
            self.assertEqual(self.student.request(path, method='HEAD', follow=False)[0],403)
            status, _, headers = self.owner.get(path)
            self.assertEqual(status,200)
            self.assertEqual(headers.get('Cache-Control'),'private, no-store')
        directory = self.owner.get('/admin/users')[1]
        self.assertIn('Test Learner',directory)
        self.assertIn('learner-v29@example.test',directory)
        self.assertIn(f'/admin/user?id={self.student_id}',directory)
        detail = self.owner.get(f'/admin/user?id={self.student_id}')[1]
        for value in ('Test Learner','learner-v29@example.test','+250 788 555 555','Physics','Secondary'):
            self.assertIn(value,detail)
        for value in ('password_hash', 'StudentPass123!', 'salt', 'token_hash'):
            self.assertNotIn(value,detail)
        self.assertIn(f'#user-{self.student_id}',detail)
        self.assertIn(f'id=\'user-{self.student_id}\'', self.owner.get('/admin')[1])
        self.assertEqual(self.owner.get('/admin/user?id=bad')[0],404)
        self.assertEqual(self.owner.get('/admin/user?id=9999999')[0],404)
        self.assertNotIn("href='/admin/users'",self.student.get('/dashboard')[1])

    def test_profile_photo_is_visible_only_to_owner_and_its_user(self):
        gif=base64.b64encode(b'GIF89a'+b'\x00'*20).decode()
        status,body,_=self.student.json('/api/profile-photo',{'filename':'safe.gif','mime':'image/gif','data':gif},self.student_csrf)
        self.assertEqual(status,200)
        photo=json.loads(body)['url']
        self.assertIn(photo,self.owner.get('/admin/users')[1])
        self.assertIn(photo,self.owner.get(f'/admin/user?id={self.student_id}')[1])
        self.assertEqual(self.owner.get(photo)[0],200)
        self.assertEqual(self.student.get(photo)[0],200)
        self.assertEqual(Client(self.base).get(photo,follow=False)[0],303)
        other=Client(self.base)
        other.post('/signup',{'name':'Another Learner','email':'other-v29@example.test','password':'StudentPass123!'})
        with server.db() as db:
            oid=db.execute('SELECT id FROM users WHERE email=?',('other-v29@example.test',)).fetchone()['id']
        self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':oid,'action':'grant'})
        other.post('/login',{'email':'other-v29@example.test','password':'StudentPass123!'})
        self.assertEqual(other.get(photo,follow=False)[0],403)

    def test_profile_values_are_html_escaped(self):
        with server.db() as db:
            db.execute('UPDATE users SET name=?, career=? WHERE id=?', ('<script>Student</script>','<b>Private</b>',self.student_id))
        page = self.owner.get(f'/admin/user?id={self.student_id}')[1]
        self.assertIn('&lt;script&gt;Student&lt;/script&gt;',page)
        self.assertNotIn('<script>Student</script>',page)
        self.assertNotIn('<b>Private</b>',page)

    def test_directory_pagination(self):
        salt, hashed = server.hash_password('LocalTestPassword!')
        with server.db() as db:
            for i in range(27):
                db.execute('INSERT INTO users(name,email,password_hash,salt,created_at) VALUES(?,?,?,?,?)',
                           (f'Learner {i}',f'pagination-{i}@example.test',hashed,salt,server.now_iso()))
        first = self.owner.get('/admin/users?page=1')[1]
        second = self.owner.get('/admin/users?page=2')[1]
        self.assertIn('Page 1 of 2',first); self.assertIn('Page 2 of 2',second)
        self.assertIn('pagination-26@example.test',first)
        self.assertNotIn('pagination-0@example.test',first)
        self.assertIn('pagination-0@example.test',second)

    def test_exam_links_never_enrol_and_redirect_old_buttons(self):
        self.assertEqual(Client(self.base).get('/exams',follow=False)[0],303)
        status, page, _ = self.student.get('/exams')
        self.assertEqual(status,200)
        self.assertIn('official exam site',page.lower())
        self.assertNotIn('action="/course/enrol"',page)
        for exam in server.EXAM_PREP:
            self.assertEqual(urlparse(exam['url']).scheme,'https')
            self.assertIn(server.e(exam['url']),page)
        status,_,headers = self.student.post('/course/enrol', {'csrf':self.student_csrf,'kind':'exam','course_key':'SAT'},follow=False)
        self.assertEqual(status,303); self.assertEqual(headers['Location'],server.EXAM_PREP[0]['url'])
        status,_,headers = self.student.post('/course/enrol', {'csrf':self.student_csrf,'kind':'exam','course_key':'IELTS / TOEFL'},follow=False)
        self.assertEqual(status,303); self.assertEqual(headers['Location'],'/exams')
        with server.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) n FROM course_enrolments WHERE kind='exam'").fetchone()['n'],0)
        self.assertNotIn('Start preparing',self.student.get('/dashboard')[1])
        self.assertEqual(self.student.post('/course/enrol', {'csrf':self.student_csrf,'kind':'course','course_key':'Example course'})[0],200)
        with server.db() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) n FROM course_enrolments WHERE kind='course'").fetchone()['n'],1)


if __name__ == '__main__': unittest.main()
