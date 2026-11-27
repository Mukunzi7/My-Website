"""v28 public guides, checked dates and private planning on disposable databases.

The same HTTP tests are run against SQLite and isolated loopback PostgreSQL. No
real mail, external links, production accounts or live database are touched.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import io
import os
from pathlib import Path
import re
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlencode, urlparse
import urllib.request
import xml.etree.ElementTree as ET
from PIL import Image

import growth_content
import server
from test_v17 import Client


def cards(page):
    return '\n'.join(re.findall(r'<article class="listing-card">.*?</article>', page, re.S))


class DeadlineLogicTests(unittest.TestCase):
    def test_only_single_unambiguous_dates_are_interpreted(self):
        cases = {
            '2026-11-01': date(2026, 11, 1),
            '1 November 2026, 23:59 UTC (qualification)': date(2026, 11, 1),
            '9 February 2028': date(2028, 2, 9),
            '2026 applications closed; 2027 to be announced': None,
            '2026-11-01 or 2026-12-01': None,
            'Spring 2027': None,
            '2026-02-30': None,
            '1 November 2026, 23:59 PST': None,
            'See official page': None,
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw): self.assertEqual(server.listed_deadline_date(raw), expected)
        self.assertIn('Past listed date', server.deadline_badge('1 November 2026, 23:59 UTC (qualification)', date(2026,11,27)))
        self.assertIn('unconfirmed', server.deadline_badge('Spring 2027', date(2026,11,27)))
        self.assertIn('Closed or past cycle noted', server.deadline_badge('2026 applications closed; 2027 to be announced'))
        self.assertIn('unconfirmed', server.deadline_badge('Registration not yet closed; date unknown'))
        self.assertTrue(server.deadline_matches({'deadline':'2026 applications closed; next cycle unknown','url':'https://example.org'},'past',date(2026,11,27)))
        self.assertNotIn('open', server.deadline_badge('2026-12-02', date(2026,11,27)).lower())

    def test_review_snapshots_filters_and_on_site_reminder_limits(self):
        today = date(2026, 11, 27)
        item = {'deadline':'2026-12-01','url':'https://example.org/official',
                'review_checked_at':'2026-11-27T12:34:00+00:00', 'review_availability':'open',
                'review_deadline_snapshot':'2026-12-01','review_url_snapshot':'https://example.org/official',
                'tracker_status':'preparing','reminder_days':7}
        self.assertIn('Last checked by the owner', server.listing_review_note(item))
        self.assertIn('in 4 days', server.tracker_reminder(item, today))
        self.assertTrue(server.deadline_matches(item, 'next30', today))
        self.assertFalse(server.deadline_matches(item, 'past', today))
        for changes in ({'tracker_status':'applied'}, {'tracker_status':'awaiting'},
                        {'reminder_days':0}, {'reminder_days':3},
                        {'deadline':'See source'}, {'review_availability':'closed'}):
            with self.subTest(changes=changes): self.assertEqual(server.tracker_reminder({**item, **changes}, today), '')
        closed = {**item, 'review_availability':'closed'}
        self.assertTrue(server.deadline_matches(closed,'past',today))
        self.assertFalse(server.deadline_matches(closed,'upcoming',today))
        self.assertEqual(server.tracker_reminder(item, date(2026,12,2)), '')
        stale = {**item, 'url':'https://example.org/new'}
        self.assertEqual(server.current_listing_review(stale), ('','unknown'))
        self.assertIn('No owner check recorded', server.listing_review_note(stale))


class GrowthHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.ScholarHandler)
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True); cls.thread.start()
        cls.base = f'http://127.0.0.1:{cls.httpd.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.thread.join(timeout=3)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='70scholar-v28-test-'); self.addCleanup(self.tmp.cleanup)
        pg_url = os.environ.get('SCHOLAR70_TEST_DATABASE_URL', '')
        if pg_url and (urlparse(pg_url).hostname or '').lower() not in ('127.0.0.1','localhost','::1'):
            raise RuntimeError('Tests may only use disposable loopback PostgreSQL.')
        values = {'DATABASE_URL':pg_url, 'DB_PATH':Path(self.tmp.name)/'test.sqlite3',
                  'UPLOAD_DIR':Path(self.tmp.name)/'uploads', 'CLOUD_STORAGE':None,
                  'EMAIL_ENABLED':False, 'EMAIL_PROVIDER':'', 'BIRD_API_KEY':'', 'SMTP_HOST':'',
                  'APP_BASE_URL':'https://seven0scholar-7cjc.onrender.com'}
        for key,value in values.items():
            patcher = mock.patch.object(server,key,value); patcher.start(); self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ, {'ADMIN_PASSWORD':'TestOwnerPassword123!', 'RENDER':''})
        patcher.start(); self.addCleanup(patcher.stop)
        server.init_db()
        self.owner = Client(self.base)
        self.assertEqual(self.owner.post('/login', {'email':server.OWNER_ADMIN_EMAIL,'password':'TestOwnerPassword123!'})[0],200)
        self.owner_csrf = self.owner.csrf('/admin')
        self.a, self.a_id, self.a_csrf = self.create_student('Student Alpha', 'alpha-v28@example.test')
        self.b, self.b_id, self.b_csrf = self.create_student('Student Beta', 'beta-v28@example.test')
        today = datetime.now(timezone.utc).date()
        self.today = today
        self.soon = self.insert('Scholarship','V28 Soon Scholarship','Rwanda / East Africa','Secondary school', (today+timedelta(days=4)).isoformat())
        self.closed = self.insert('Scholarship','V28 Closed Scholarship','Rwanda','Secondary school', (today+timedelta(days=10)).isoformat())
        self.old = self.insert('Scholarship','V28 Old Scholarship','Rwanda','Secondary school', (today-timedelta(days=4)).strftime('%-d %B %Y') + ', 23:59 UTC (qualification)')
        self.unknown = self.insert('Scholarship','V28 Unconfirmed Scholarship','Rwanda','Secondary school', 'Next cycle: check organiser')
        self.comp = self.insert('Competition','V28 Physics Competition','Rwanda','High-school students', (today+timedelta(days=4)).isoformat())
        self.other = self.insert('Scholarship','V28 Overseas Scholarship','Canada','Undergraduate', (today+timedelta(days=90)).isoformat())

    def row(self, sql, args=()):
        with server.db() as conn: return conn.execute(sql,args).fetchone()

    def create_student(self, name, email):
        client = Client(self.base)
        self.assertEqual(client.post('/signup', {'name':name, 'email':email, 'password':'StudentPassword123!'})[0],200)
        uid = self.row('SELECT id FROM users WHERE email=?',(email,))['id']
        self.assertEqual(self.owner.post('/admin/user/action', {'csrf':self.owner_csrf, 'user_id':uid, 'action':'grant'})[0],200)
        self.assertEqual(client.post('/login', {'email':email, 'password':'StudentPassword123!'})[0],200)
        return client,uid,client.csrf()

    def insert(self, kind, title, country, level, deadline):
        with server.db() as conn:
            return conn.execute('''INSERT INTO opportunities(type,title,provider,country,level,deadline,url,summary,tags,source,created_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)''', (kind,title,'Synthetic organiser',country,level,deadline,
                'https://example.org/official','Synthetic test only; verify details.','test', 'Test source',server.now_iso())).lastrowid

    def review_form(self, oid, **changes):
        row = self.row('SELECT * FROM opportunities WHERE id=?',(oid,))
        fields = {'csrf':self.owner_csrf,'opportunity_id':str(oid), 'revision':server.opportunity_revision(row),
                  'deadline':row['deadline'],'url':row['url'],'summary':row['summary'],
                  'availability':'unknown','confirmed':'1','return_q':'V28','return_page':'1'}
        fields.update(changes)
        return fields

    def test_public_guides_metadata_sitemap_and_gates(self):
        anon = Client(self.base)
        status, home, _ = anon.request('/', headers={'Host':'attacker.invalid'})
        self.assertEqual(status,200)
        self.assertIn('<title>Scholarships, Competitions &amp; Student Projects — 70Scholar</title>',home)
        self.assertIn('property="og:image" content="https://seven0scholar-7cjc.onrender.com/static/images/social-preview.jpg"',home)
        self.assertIn('rel="canonical" href="https://seven0scholar-7cjc.onrender.com/"',home)
        self.assertNotIn('attacker.invalid', home)
        self.assertIn('/static/images/hero-school-group.jpg?',home)
        self.assertIn('/static/images/seven-scholars-mark.jpg?',home)
        self.assertIn('id="slideshow"',home)
        self.assertIn('No student stories have been shared yet.',home)
        self.assertNotIn('V28 Soon Scholarship',home)
        for path in growth_content.PUBLIC_CONTENT_PATHS:
            with self.subTest(path=path):
                status,page,_ = anon.get(path,follow=False)
                self.assertEqual(status,200)
                self.assertIn(f'rel="canonical" href="https://seven0scholar-7cjc.onrender.com{path}"',page)
                self.assertNotIn('V28 Soon Scholarship',page)
                self.assertEqual(anon.request(path,method='HEAD',follow=False)[0],200)
        for path in ('/opportunities','/competitions','/programs','/tracker','/dashboard','/admin/opportunities'):
            status,_,headers=anon.get(path,follow=False)
            self.assertEqual(status,303); self.assertTrue(headers['Location'].startswith('/login?next='))
        self.assertEqual(self.b.get('/admin/opportunities',follow=False)[0],403)
        status, xml, _ = anon.get('/sitemap.xml'); self.assertEqual(status,200)
        locs = [el.text for el in ET.fromstring(xml).findall('{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc')]
        expected = ['https://seven0scholar-7cjc.onrender.com' + p for p in ('/','/signup','/login',*growth_content.PUBLIC_CONTENT_PATHS)]
        self.assertEqual(locs,expected)
        with urllib.request.urlopen(self.base+'/static/images/social-preview.jpg',timeout=10) as r:
            data = r.read(); self.assertEqual(r.headers['Content-Type'],'image/jpeg')
            with Image.open(io.BytesIO(data)) as im: self.assertEqual(im.size,(1200,630))
        with urllib.request.urlopen(self.base+'/static/styles.css?v='+server.APP_VERSION,timeout=10) as r:
            self.assertIn('max-age=86400', r.headers['Cache-Control'])
        first_slide = self.row('SELECT bundled_path FROM slideshow_photos ORDER BY position,id LIMIT 1')['bundled_path']
        with urllib.request.urlopen(self.base+'/static/images/slides/'+first_slide+'?v='+server.APP_VERSION,timeout=10) as r:
            self.assertEqual(r.headers['Cache-Control'],'no-store')
        self.assertIn('data-src="/static/images/slides/',home)

    def test_filters_respect_listing_text_dates_and_separate_competitions(self):
        with server.db() as conn:
            row=conn.execute('SELECT * FROM opportunities WHERE id=?',(self.closed,)).fetchone()
            conn.execute('INSERT INTO opportunity_checks(opportunity_id,checked_at,checked_by,availability,deadline_snapshot,url_snapshot) VALUES(?,?,?,?,?,?)',
                         (self.closed,server.now_iso(),self.a_id,'closed',row['deadline'],row['url']))
        query = {'q':'V28', 'country':'rWaNdA', 'level':'secondary','deadline':'next30'}
        page = self.a.get('/opportunities?'+urlencode(query))[1]; found = cards(page)
        self.assertIn('V28 Soon Scholarship',found)
        for absent in ('V28 Closed Scholarship','V28 Old Scholarship','V28 Unconfirmed Scholarship','V28 Physics Competition','V28 Overseas Scholarship'):
            self.assertNotIn(absent,found)
        comp = cards(self.a.get('/competitions?'+urlencode(query))[1])
        self.assertIn('V28 Physics Competition',comp); self.assertNotIn('V28 Soon Scholarship',comp)
        past = cards(self.a.get('/opportunities?'+urlencode({'q':'V28','deadline':'past'}))[1])
        self.assertIn('V28 Old Scholarship',past); self.assertIn('V28 Closed Scholarship',past)
        self.assertNotIn('V28 Soon Scholarship',past)
        unspecified = cards(self.a.get('/opportunities?'+urlencode({'q':'V28','deadline':'unspecified'}))[1])
        self.assertIn('V28 Unconfirmed Scholarship',unspecified); self.assertNotIn('V28 Old Scholarship',unspecified)
        escaped = self.a.get('/opportunities?'+urlencode({'country':'<script>bad</script>'}))[1]
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;',escaped); self.assertNotIn('<script>bad</script>',escaped)
        status,_,headers=self.a.get('/opportunities?'+urlencode({'type':'Competition','country':'Rwanda','level':'secondary','deadline':'next30'}),follow=False)
        self.assertEqual(status,303)
        self.assertEqual(parse_qs(urlparse(headers['Location']).query),{'type':['Competition'],'country':['Rwanda'],'level':['secondary'],'deadline':['next30']})

    def test_private_tracker_existing_bookmarks_scope_reminders_and_removal(self):
        with server.db() as conn:
            conn.execute('INSERT INTO bookmarks(user_id,opportunity_id,created_at) VALUES(?,?,?)',(self.a_id,self.soon,server.now_iso()))
        self.assertIsNone(self.row('SELECT * FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.a_id,self.soon)))
        page=self.a.get('/tracker')[1]
        self.assertIn('V28 Soon Scholarship',page); self.assertIn('>Saved</option>',page)
        self.assertNotIn('V28 Soon Scholarship',self.b.get('/tracker')[1])
        update={'csrf':self.a_csrf,'opportunity_id':self.soon,'status':'preparing','reminder_days':'7'}
        with mock.patch.object(server,'send_email') as email:
            self.assertEqual(self.a.post('/tracker/update',{**update,'csrf':'bad'},follow=False)[0],403)
            self.assertEqual(self.a.post('/tracker/update',{**update,'reminder_days':'99'},follow=False)[0],400)
            self.assertEqual(self.b.post('/tracker/update',{**update,'csrf':self.b_csrf,'user_id':self.a_id},follow=False)[0],404)
            status,_,headers=self.a.post('/tracker/update',update,follow=False)
            self.assertEqual((status,headers['Location']),(303,'/tracker?updated=1'))
            email.assert_not_called()
        self.assertIn('Listed date is in 4 days (UTC)',self.a.get('/dashboard')[1])
        self.assertIn('not emails, texts or push notifications',self.a.get('/tracker')[1])
        self.assertNotIn('V28 Soon Scholarship',self.b.get('/dashboard')[1])
        self.assertEqual(self.b.post('/bookmark',{'csrf':self.b_csrf,'opportunity_id':self.soon},follow=False)[0],303)
        self.assertEqual(self.b.post('/tracker/update',{'csrf':self.b_csrf,'opportunity_id':self.soon,'status':'awaiting','reminder_days':'14'},follow=False)[0],303)
        self.assertEqual(self.row('SELECT status FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.a_id,self.soon))['status'],'preparing')
        self.assertEqual(self.row('SELECT status FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.b_id,self.soon))['status'],'awaiting')
        self.assertNotIn('Listed date is in 4 days (UTC)',self.b.get('/dashboard')[1])
        self.assertEqual(self.a.post('/tracker/update',{**update,'status':'applied'},follow=False)[0],303)
        self.assertNotIn('Listed date is in 4 days (UTC)',self.a.get('/dashboard')[1])
        status,_,headers=self.a.post('/bookmark',{'csrf':self.a_csrf,'opportunity_id':self.soon,'return_to':'/tracker'},follow=False)
        self.assertEqual((status,headers['Location']),(303,'/tracker'))
        self.assertIsNone(self.row('SELECT * FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.a_id,self.soon)))
        self.assertIsNotNone(self.row('SELECT * FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.b_id,self.soon)))
        self.assertIsNotNone(self.row('SELECT * FROM bookmarks WHERE user_id=? AND opportunity_id=?',(self.b_id,self.soon)))

    def test_bookmark_return_preserves_filters_without_open_redirect(self):
        target='/competitions?'+urlencode({'q':'physics & maths','country':'Rwanda','deadline':'next30'})
        status,_,headers=self.a.post('/bookmark',{'csrf':self.a_csrf,'opportunity_id':self.comp,'return_to':target},follow=False)
        self.assertEqual((status,headers['Location']),(303,target))
        status,_,headers=self.a.post('/bookmark',{'csrf':self.a_csrf,'opportunity_id':self.comp,'return_to':'https://attacker.invalid/x'},follow=False)
        self.assertEqual((status,headers['Location']),(303,'/competitions'))
        for invalid in ('//attacker.invalid','/opportunities?next=https://attacker.invalid','/tracker?next=x'):
            status,_,headers=self.a.post('/bookmark',{'csrf':self.a_csrf,'opportunity_id':self.comp,'return_to':invalid},follow=False)
            self.assertEqual((status,headers['Location']),(303,'/competitions'))

    def test_owner_attested_review_is_truthful_stale_safe_and_guarded(self):
        listing=cards(self.a.get('/opportunities?'+urlencode({'q':'V28 Soon Scholarship'}))[1])
        self.assertIn('No owner check recorded',listing); self.assertIn('Source page',listing)
        form=self.review_form(self.soon, availability='closed', summary='Synthetic current cycle was closed when checked.')
        self.assertEqual(self.a.post('/admin/opportunity/check',{**form,'csrf':self.a_csrf},follow=False)[0],403)
        self.assertEqual(self.owner.post('/admin/opportunity/check',{**form,'csrf':'wrong'},follow=False)[0],403)
        self.assertEqual(self.owner.post('/admin/opportunity/check',{**form,'confirmed':''},follow=False)[0],400)
        self.assertEqual(self.owner.post('/admin/opportunity/check',{**form,'url':'http://127.0.0.1/private'},follow=False)[0],400)
        self.assertIsNone(self.row('SELECT * FROM opportunity_checks WHERE opportunity_id=?',(self.soon,)))
        status,_,headers=self.owner.post('/admin/opportunity/check',form,follow=False)
        self.assertEqual(status,303); self.assertTrue(headers['Location'].startswith('/admin/opportunities?'))
        checked=self.row('SELECT * FROM opportunity_checks WHERE opportunity_id=?',(self.soon,))
        self.assertEqual(checked['availability'],'closed'); self.assertEqual(checked['deadline_snapshot'],form['deadline'])
        self.assertLess(abs((datetime.now(timezone.utc)-datetime.fromisoformat(checked['checked_at'])).total_seconds()),60)
        listing=cards(self.a.get('/opportunities?'+urlencode({'q':'V28 Soon Scholarship'}))[1])
        self.assertIn('Marked closed at last check',listing)
        self.assertIn('Last checked by the owner',listing)
        self.assertIn('applications were marked closed at that check',listing)
        self.assertIn('Official source',listing)
        self.assertEqual(self.owner.post('/admin/opportunity/check',form,follow=False)[0],409)
        with server.db() as conn: conn.execute('UPDATE opportunities SET url=? WHERE id=?',('https://example.org/new-cycle',self.soon))
        stale=cards(self.a.get('/opportunities?'+urlencode({'q':'V28 Soon Scholarship'}))[1])
        self.assertIn('No owner check recorded',stale); self.assertNotIn('Last checked by the owner',stale)
        self.assertIn('Source page',stale)

    def test_checked_featured_programme_survives_restart_and_uses_same_data(self):
        featured=self.row("SELECT * FROM opportunities WHERE title LIKE ?",('Research Science Institute%',))
        updated=(self.today+timedelta(days=100)).isoformat()
        form=self.review_form(featured['id'], deadline=updated, summary='Current details checked in a synthetic test.')
        self.assertEqual(self.owner.post('/admin/opportunity/check',form,follow=False)[0],303)
        server.init_db()
        after=self.row('SELECT * FROM opportunities WHERE id=?',(featured['id'],))
        self.assertEqual((after['deadline'],after['summary']),(updated,'Current details checked in a synthetic test.'))
        page=self.a.get('/programs')[1]
        self.assertIn('Current details checked in a synthetic test.',page)
        self.assertIn(updated,page); self.assertIn('Last checked by the owner',page)

    def test_v27_bookmarks_and_accounts_survive_additive_startup(self):
        with server.db() as conn:
            conn.execute('INSERT INTO bookmarks(user_id,opportunity_id,created_at) VALUES(?,?,?)',(self.a_id,self.soon,server.now_iso()))
            before=conn.execute('SELECT id,email_verified,admin_approved FROM users WHERE id=?',(self.a_id,)).fetchone()
            slide_count=conn.execute('SELECT COUNT(*) n FROM slideshow_photos').fetchone()['n']
            conn.execute('DROP TABLE application_tracker')
            conn.execute('DROP TABLE opportunity_checks')
            conn.execute('DROP TABLE success_stories')
        server.init_db()
        after=self.row('SELECT id,email_verified,admin_approved FROM users WHERE id=?',(self.a_id,))
        self.assertEqual(tuple(before[k] for k in ('id','email_verified','admin_approved')),tuple(after[k] for k in ('id','email_verified','admin_approved')))
        self.assertEqual(self.row('SELECT COUNT(*) n FROM slideshow_photos')['n'],slide_count)
        self.assertIsNotNone(self.row('SELECT * FROM bookmarks WHERE user_id=? AND opportunity_id=?',(self.a_id,self.soon)))
        self.assertIsNone(self.row('SELECT * FROM application_tracker WHERE user_id=? AND opportunity_id=?',(self.a_id,self.soon)))
        self.assertIn('V28 Soon Scholarship',self.a.get('/tracker')[1])

    def test_story_requires_owner_consent_accuracy_and_no_contact_details(self):
        story='Preparing carefully helped our group understand the application process and plan the next steps.'
        data={'csrf':self.owner_csrf,'story':story,'verified':'1','consent':'1'}
        self.assertEqual(self.a.post('/admin/story/add',{**data,'csrf':self.a_csrf},follow=False)[0],403)
        self.assertEqual(self.owner.post('/admin/story/add',{**data,'consent':''},follow=False)[0],400)
        self.assertEqual(self.owner.post('/admin/story/add',{**data,'verified':''},follow=False)[0],400)
        self.assertEqual(self.owner.post('/admin/story/add',{**data,'story':'Please contact student@example.test to read this story.'},follow=False)[0],400)
        self.assertEqual(self.owner.post('/admin/story/add',{**data,'story':'Student Alpha prepared carefully and finished an application.'},follow=False)[0],400)
        self.assertIsNone(self.row('SELECT * FROM success_stories'))
        self.assertEqual(self.owner.post('/admin/story/add',data,follow=False)[0],303)
        row=self.row('SELECT * FROM success_stories')
        self.assertEqual((row['consent_attested'],row['verified_attested']),(1,1))
        self.assertIn(story,Client(self.base).get('/')[1]); self.assertIn(story,Client(self.base).get('/trust')[1])
        self.assertEqual(self.a.post('/admin/story/delete',{'csrf':self.a_csrf,'story_id':row['id']},follow=False)[0],403)
        self.assertEqual(self.owner.post('/admin/story/delete',{'csrf':self.owner_csrf,'story_id':row['id']},follow=False)[0],303)
        self.assertNotIn(story,Client(self.base).get('/')[1])
        self.assertIn('No student stories have been shared yet.',Client(self.base).get('/trust')[1])


if __name__=='__main__': unittest.main(verbosity=2)
