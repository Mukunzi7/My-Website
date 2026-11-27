"""Security and integration checks for optional Google sign-in.

Tests use fake client credentials, a disposable local database and synthetic
identities. They never call Google or send real email.
"""
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlencode
from unittest import mock
import base64
import contextlib
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest

from test_v17 import Client
import google_oauth
import server

CLIENT_ID = '123456789-testclient.apps.googleusercontent.com'
SECRET = 'synthetic-google-secret-never-real'
BASE_URL = 'https://70scholar.example.com'


class GoogleClaimTests(unittest.TestCase):
    def claims(self):
        return {'iss':'https://accounts.google.com','aud':CLIENT_ID,'azp':CLIENT_ID,
                'sub':'subject-123','email':'Learner@Example.org','email_verified':True,
                'name':'Real Student','nonce':'known-nonce'}

    def test_authorization_uses_state_nonce_and_pkce(self):
        verifier=google_oauth.new_pkce_verifier()
        url=google_oauth.authorization_url(CLIENT_ID, BASE_URL+'/auth/google/callback','state','nonce',verifier)
        p=urlparse(url); q=parse_qs(p.query)
        self.assertEqual((p.scheme,p.netloc),('https','accounts.google.com'))
        self.assertEqual(q['response_type'],['code'])
        self.assertEqual(q['scope'],['openid email profile'])
        self.assertEqual(q['access_type'],['online'])
        self.assertEqual(q['code_challenge_method'],['S256'])
        self.assertEqual(q['code_challenge'],[base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()])
        self.assertNotIn(SECRET,url)

    def test_application_claim_validation(self):
        good=self.claims()
        self.assertEqual(google_oauth.normalize_verified_claims(good, expected_nonce='known-nonce',client_id=CLIENT_ID),
                         {'subject':'subject-123','email':'learner@example.org','name':'Real Student'})
        bad_variants=[{'aud':'wrong'}, {'azp':'wrong'}, {'iss':'https://evil.example'},
                      {'nonce':'wrong'}, {'nonce':'🛑'}, {'sub':''}, {'sub':'new\nline'},
                      {'email_verified':False}, {'email_verified':'true'}, {'email':'bad'},
                      {'email':None}]
        for changes in bad_variants:
            with self.subTest(changes=changes), self.assertRaises(google_oauth.GoogleSignInError):
                google_oauth.normalize_verified_claims({**good,**changes}, expected_nonce='known-nonce',client_id=CLIENT_ID)

    def test_real_signature_and_token_validation_without_network(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from google.auth import crypt, jwt
        from google.auth.transport import requests as google_requests
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        private=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption())
        public=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        signer=crypt.RSASigner.from_string(private,key_id='local-test-key')
        now=int(time.time())
        claims={**self.claims(),'iat':now-5,'exp':now+300}
        cert_reply=mock.Mock(status=200,data=json.dumps({'local-test-key':public}).encode())
        def exchange_for(payload):
            token=jwt.encode(signer,payload,key_id='local-test-key').decode()
            token_reply=mock.Mock(status_code=200,content=b'valid-size')
            token_reply.json.return_value={'id_token':token,'access_token':'discarded-test-token'}
            with mock.patch('requests.post',return_value=token_reply) as post, \
                 mock.patch.object(google_requests.Request,'__call__',return_value=cert_reply):
                result=google_oauth.exchange_and_verify('one-use-code','test-verifier','known-nonce',
                    client_id=CLIENT_ID,client_secret=SECRET,redirect_uri=BASE_URL+'/auth/google/callback')
                self.assertEqual(post.call_args.args[0],google_oauth.TOKEN_ENDPOINT)
                self.assertFalse(post.call_args.kwargs['allow_redirects'])
                self.assertEqual(post.call_args.kwargs['data']['code_verifier'],'test-verifier')
                return result
        self.assertEqual(exchange_for(claims)['subject'],'subject-123')
        for changes in ({'aud':'wrong'}, {'iss':'https://evil.example'}, {'exp':now-100}, {'nonce':'wrong'}):
            with self.subTest(changes=changes), self.assertRaises(google_oauth.GoogleSignInError):
                exchange_for({**claims,**changes})
        other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        other_signer=crypt.RSASigner.from_string(other.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()),key_id='local-test-key')
        bad_token=jwt.encode(other_signer,claims,key_id='local-test-key').decode()
        bad_reply=mock.Mock(status_code=200,content=b'valid-size'); bad_reply.json.return_value={'id_token':bad_token}
        with mock.patch('requests.post',return_value=bad_reply), \
             mock.patch.object(google_requests.Request,'__call__',return_value=cert_reply), \
             self.assertRaises(google_oauth.GoogleSignInError):
            google_oauth.exchange_and_verify('one-use-code','test-verifier','known-nonce',
                client_id=CLIENT_ID,client_secret=SECRET,redirect_uri=BASE_URL+'/auth/google/callback')


class GoogleFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd=ThreadingHTTPServer(('127.0.0.1',0),server.ScholarHandler)
        cls.thread=threading.Thread(target=cls.httpd.serve_forever,daemon=True); cls.thread.start()
        cls.base=f'http://127.0.0.1:{cls.httpd.server_address[1]}'

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close(); cls.thread.join(timeout=3)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='70scholar-v29-google-'); self.addCleanup(self.tmp.cleanup)
        for name,value in [('DB_PATH',Path(self.tmp.name)/'test.sqlite3'),('UPLOAD_DIR',Path(self.tmp.name)/'uploads'),
                           ('EMAIL_ENABLED',False),('APP_BASE_URL',BASE_URL),('GOOGLE_SIGNIN_ENABLED',True),
                           ('GOOGLE_CLIENT_ID',CLIENT_ID),('GOOGLE_CLIENT_SECRET',SECRET),('GOOGLE_SIGNIN_TEST_EMAILS','')]:
            patch=mock.patch.object(server,name,value); patch.start(); self.addCleanup(patch.stop)
        with mock.patch.dict(os.environ,{'ADMIN_PASSWORD':'TestOwnerPassword123!'}): server.init_db()
        self.owner=Client(self.base)
        self.assertEqual(self.owner.post('/login',{'email':server.OWNER_ADMIN_EMAIL,'password':'TestOwnerPassword123!'})[0],200)
        self.owner_csrf=self.owner.csrf('/admin')

    def row(self,sql,args=()):
        with server.db() as db: return db.execute(sql,args).fetchone()

    def start(self,client,link=False,csrf=''):
        if link: status,_,headers=client.post('/account/google/connect',{'csrf':csrf},follow=False)
        else: status,_,headers=client.get('/auth/google/start',follow=False)
        self.assertEqual(status,303)
        parsed=urlparse(headers['Location']); self.assertEqual(parsed.netloc,'accounts.google.com')
        q=parse_qs(parsed.query); self.assertEqual(q['redirect_uri'],[BASE_URL+'/auth/google/callback'])
        state=q['state'][0]
        saved=self.row('SELECT * FROM google_auth_states WHERE state_hash=?',(server.token_hash(state),))
        self.assertIsNotNone(saved)
        self.assertEqual(q['nonce'][0],saved['nonce'])
        self.assertEqual(q['code_challenge'][0],base64.urlsafe_b64encode(hashlib.sha256(saved['verifier'].encode()).digest()).rstrip(b'=').decode())
        return state,saved

    def callback(self,client,state,identity,code='local-one-time-code'):
        path='/auth/google/callback?'+urlencode({'state':state,'code':code})
        with mock.patch.object(google_oauth,'exchange_and_verify',return_value=identity) as verify:
            result=client.get(path,follow=False)
        return result,verify

    def test_disabled_hides_button_and_fails_closed(self):
        for field,value in [('GOOGLE_SIGNIN_ENABLED',False),('GOOGLE_CLIENT_SECRET',''),
                            ('APP_BASE_URL','http://not-https.example.com'),('GOOGLE_SIGNIN_TEST_EMAILS','not-an-email')]:
            with self.subTest(field=field), mock.patch.object(server,field,value):
                anon=Client(self.base)
                self.assertNotIn('Sign in with Google',anon.get('/login')[1])
                self.assertEqual(anon.get('/auth/google/start',follow=False)[0],503)
                self.assertEqual(self.row('SELECT COUNT(*) n FROM google_auth_states')['n'],0)

    def test_explicit_testing_allowlist_controls_new_logins(self):
        with mock.patch.object(server,'GOOGLE_SIGNIN_TEST_EMAILS',' permitted@example.org, Other@example.org '):
            denied=Client(self.base); state,_=self.start(denied)
            identity={'subject':'not-on-list','email':'elsewhere@example.org','name':'Different Learner'}
            self.assertEqual(self.callback(denied,state,identity)[0][0],403)
            self.assertIsNone(self.row('SELECT id FROM users WHERE email=?',(identity['email'],)))
            allowed=Client(self.base); state,_=self.start(allowed)
            self.assertEqual(self.callback(allowed,state,{**identity,'email':'permitted@example.org'})[0][0],303)
            self.assertIn('Enabled for listed test emails only',self.owner.get('/admin')[1])

    def test_new_google_account_session_is_separate_from_email_proof(self):
        anon=Client(self.base)
        self.assertIn('Sign in with Google',anon.get('/login')[1])
        state,saved=self.start(anon)
        identity={'subject':'google-sub-1','email':'new-google@example.org','name':'New Google Learner'}
        (status,_,headers),verify=self.callback(anon,state,identity)
        self.assertEqual(status,303); self.assertEqual(headers['Location'],'/dashboard')
        self.assertEqual(headers['Referrer-Policy'],'no-referrer')
        self.assertEqual(verify.call_args.args[:3],('local-one-time-code',saved['verifier'],saved['nonce']))
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_auth_states')['n'],0)
        row=self.row('SELECT * FROM users WHERE email=?',(identity['email'],))
        self.assertEqual((row['email_verified'],row['admin_approved'],row['banned']),(0,0,0))
        self.assertEqual(self.row('SELECT origin FROM google_identities WHERE user_id=?',(row['id'],))['origin'],'google_signup')
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_session_proofs')['n'],1)
        status,dashboard,_=anon.get('/dashboard'); self.assertEqual(status,200)
        self.assertIn('Signed in with Google',dashboard)
        self.assertIn('not independently verified',anon.get('/account')[1])
        # An ordinary session without Google proof cannot inherit Google access.
        with server.db() as db:
            db.execute('INSERT INTO sessions(token_hash,user_id,csrf,created_at,expires_at) VALUES(?,?,?,?,?)',
                (server.token_hash('forged-test-cookie'),row['id'],'fakecsrf',server.now_iso(),
                 (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat(timespec='seconds')))
        other=Client(self.base)
        status,_,_=other.request('/dashboard',headers={'Cookie':server.SESSION_COOKIE+'=forged-test-cookie'},follow=False)
        self.assertEqual(status,303)
        csrf=anon.csrf(); anon.post('/logout',{'csrf':csrf},follow=False)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_session_proofs')['n'],0)
        # A changed Google email does not silently change the local account or identity.
        state,_=self.start(anon)
        self.assertEqual(self.callback(anon,state,{**identity,'email':'changed@example.org'})[0][0],303)
        self.assertEqual(self.row('SELECT email FROM users WHERE id=?',(row['id'],))['email'],identity['email'])

    def test_existing_account_requires_explicit_link_and_preserves_user(self):
        person=Client(self.base)
        person.post('/signup',{'name':'Existing Student','email':'existing@example.org','password':'StudentPass123!'})
        uid=self.row('SELECT id FROM users WHERE email=?',('existing@example.org',))['id']
        self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':uid,'action':'grant'})
        anonymous=Client(self.base); state,_=self.start(anonymous)
        identity={'subject':'google-existing','email':'existing@example.org','name':'Existing Student'}
        (status,body,_),_=self.callback(anonymous,state,identity)
        self.assertEqual(status,409); self.assertIn('existing 70Scholar account',body)
        self.assertIsNone(self.row('SELECT * FROM google_identities WHERE subject=?',(identity['subject'],)))
        self.assertEqual(person.post('/login',{'email':'existing@example.org','password':'StudentPass123!'})[0],200)
        csrf=person.csrf('/account')
        self.assertEqual(person.post('/account/google/connect',{'csrf':'wrong'},follow=False)[0],403)
        state,_=self.start(person,link=True,csrf=csrf)
        (status,_,headers),_=self.callback(person,state,identity)
        self.assertEqual(status,303); self.assertEqual(headers['Location'],'/account?google=linked')
        row=self.row('SELECT * FROM users WHERE id=?',(uid,))
        self.assertEqual((row['email_verified'],row['admin_approved']),(0,1))
        self.assertEqual(self.row('SELECT origin FROM google_identities WHERE user_id=?',(uid,))['origin'],'linked_existing')
        self.assertIn('A Google account is connected',person.get('/account')[1])
        person.post('/logout',{'csrf':csrf},follow=False)
        state,_=self.start(person)
        self.assertEqual(self.callback(person,state,identity)[0][0],303)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM users WHERE email=?',('existing@example.org',))['n'],1)
        self.assertEqual(person.get('/dashboard')[0],200)

    def test_revoking_existing_grant_cannot_be_bypassed_with_google(self):
        person=Client(self.base); email='grant-google@example.org'
        person.post('/signup',{'name':'Grant Learner','email':email,'password':'StudentPass123!'})
        uid=self.row('SELECT id FROM users WHERE email=?',(email,))['id']
        action=lambda name:self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':uid,'action':name})
        self.assertEqual(action('grant')[0],200)
        person.post('/login',{'email':email,'password':'StudentPass123!'})
        csrf=person.csrf('/account'); state,_=self.start(person,link=True,csrf=csrf)
        identity={'subject':'grant-existing','email':email,'name':'Grant Learner'}
        self.assertEqual(self.callback(person,state,identity)[0][0],303)
        person.post('/logout',{'csrf':csrf},follow=False)
        state,_=self.start(person); self.assertEqual(self.callback(person,state,identity)[0][0],303)
        status,body,_=action('revoke'); self.assertEqual(status,200); self.assertIn('Use Block',body)
        self.assertEqual(person.get('/dashboard',follow=False)[0],303)
        detail=self.owner.get(f'/admin/user?id={uid}')[1]
        self.assertIn('Awaiting access',detail); self.assertIn('Connected',detail)
        state,_=self.start(person)
        self.assertEqual(self.callback(person,state,identity)[0][0],403)
        self.assertEqual(person.post('/login',{'email':email,'password':'StudentPass123!'},follow=False)[0],403)
        self.assertEqual(action('grant')[0],200)
        state,_=self.start(person); self.assertEqual(self.callback(person,state,identity)[0][0],303)

    def test_revoke_during_link_network_exchange_cannot_link(self):
        person=Client(self.base); email='link-race@example.org'
        person.post('/signup',{'name':'Race Learner','email':email,'password':'StudentPass123!'})
        uid=self.row('SELECT id FROM users WHERE email=?',(email,))['id']
        self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':uid,'action':'grant'})
        person.post('/login',{'email':email,'password':'StudentPass123!'})
        state,_=self.start(person,link=True,csrf=person.csrf('/account'))
        identity={'subject':'link-race-sub','email':email,'name':'Race Learner'}
        def revoke_then_return(*args,**kwargs):
            self.assertEqual(self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':uid,'action':'revoke'})[0],200)
            return identity
        with mock.patch.object(google_oauth,'exchange_and_verify',side_effect=revoke_then_return):
            status,_,_=person.get('/auth/google/callback?'+urlencode({'state':state,'code':'fake'}),follow=False)
        self.assertEqual(status,409)
        self.assertIsNone(self.row('SELECT * FROM google_identities WHERE subject=?',(identity['subject'],)))

    def test_link_rejects_email_mismatch_and_session_change(self):
        csrf=self.owner.csrf('/account')
        state,_=self.start(self.owner,link=True,csrf=csrf)
        identity={'subject':'different-sub','email':'other@example.org','name':'Other Person'}
        (status,body,_),_=self.callback(self.owner,state,identity)
        self.assertEqual(status,409); self.assertIn('same email',body)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_identities')['n'],0)
        state,_=self.start(self.owner,link=True,csrf=csrf)
        self.owner.post('/logout',{'csrf':csrf},follow=False)
        (status,_,_),verify=self.callback(self.owner,state,{**identity,'email':server.OWNER_ADMIN_EMAIL})
        self.assertEqual(status,403); verify.assert_not_called()

    def test_state_bound_to_browser_single_use_expiry_and_log_redaction(self):
        a,b=Client(self.base),Client(self.base)
        state,_=self.start(a)
        identity={'subject':'secure-sub','email':'secure@example.org','name':'Secure Person'}
        (status,_,_),verify=self.callback(b,state,identity)
        self.assertEqual(status,400); verify.assert_not_called()
        captured=io.StringIO()
        with contextlib.redirect_stderr(captured):
            self.assertEqual(self.callback(a,state,identity,code='sensitive-fake-code')[0][0],303)
        self.assertNotIn('sensitive-fake-code',captured.getvalue())
        self.assertNotIn(state,captured.getvalue())
        self.assertIn('[redacted]',captured.getvalue())
        self.assertEqual(self.callback(a,state,identity)[0][0],400)
        c=Client(self.base); state,_=self.start(c)
        with server.db() as db: db.execute('UPDATE google_auth_states SET expires_at=? WHERE state_hash=?',('2000-01-01T00:00:00+00:00',server.token_hash(state)))
        (status,_,_),verify=self.callback(c,state,identity)
        self.assertEqual(status,400); verify.assert_not_called()

    def test_blocked_google_user_cannot_sign_in(self):
        student=Client(self.base); identity={'subject':'blocked-sub','email':'blocked@example.org','name':'Blocked Learner'}
        state,_=self.start(student); self.assertEqual(self.callback(student,state,identity)[0][0],303)
        uid=self.row('SELECT id FROM users WHERE email=?',(identity['email'],))['id']
        action=lambda name:self.owner.post('/admin/user/action',{'csrf':self.owner_csrf,'user_id':uid,'action':name})
        action('ban')
        self.assertEqual(student.get('/dashboard',follow=False)[0],303)
        state,_=self.start(student)
        self.assertEqual(self.callback(student,state,identity)[0][0],403)
        self.assertEqual(student.get('/dashboard',follow=False)[0],303)
        action('unban')
        state,_=self.start(student); self.assertEqual(self.callback(student,state,identity)[0][0],303)
        action('grant'); action('revoke')
        self.assertEqual(student.get('/dashboard',follow=False)[0],303)
        # A Google-created account can authenticate with Google independently of a manual grant.
        state,_=self.start(student); self.assertEqual(self.callback(student,state,identity)[0][0],303)

    def test_google_user_password_needs_independent_email_or_owner_grant(self):
        student=Client(self.base); identity={'subject':'pw-sub','email':'pw-google@example.org','name':'Password Learner'}
        state,_=self.start(student); self.assertEqual(self.callback(student,state,identity)[0][0],303)
        uid=self.row('SELECT id FROM users WHERE email=?',(identity['email'],))['id']
        csrf=student.csrf('/account')
        self.assertEqual(student.post('/account/password',{'csrf':csrf,'current_password':'GooglePassword123!',
                         'new_password':'LocalPassword123!'},follow=False)[0],400)
        self.assertEqual(Client(self.base).post('/login',{'email':identity['email'],'password':'GooglePassword123!'},follow=False)[0],401)
        # Locally generated tokens simulate delivered links; no real email is sent.
        verify=server.create_email_token(uid,'verify_email')
        self.assertEqual(student.get('/verify-email?'+urlencode({'token':verify}))[0],200)
        reset=server.create_email_token(uid,'password_reset')
        self.assertEqual(student.post('/reset-password',{'token':reset,'password':'LocalPassword123!'},follow=False)[0],200)
        self.assertEqual(student.get('/dashboard',follow=False)[0],303)
        self.assertEqual(student.post('/login',{'email':identity['email'],'password':'LocalPassword123!'})[0],200)
        self.assertEqual(self.row('SELECT email_verified FROM users WHERE id=?',(uid,))['email_verified'],1)

    def test_concurrent_callbacks_consume_state_once(self):
        student=Client(self.base); state,_=self.start(student)
        path='/auth/google/callback?'+urlencode({'state':state,'code':'parallel-fake-code'})
        identity={'subject':'one-use-sub','email':'one-use@example.org','name':'One Use'}
        def callback(_):
            client=Client(self.base)
            return client.request(path,headers={'Cookie':server.GOOGLE_STATE_COOKIE+'='+state},follow=False)[0]
        def slow_verify(*args,**kwargs):
            time.sleep(.15)
            return identity
        with mock.patch.object(google_oauth,'exchange_and_verify',side_effect=slow_verify) as verify:
            with ThreadPoolExecutor(max_workers=2) as pool:
                statuses=list(pool.map(callback,range(2)))
        self.assertEqual(sorted(statuses),[303,400])
        self.assertEqual(verify.call_count,1)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_identities WHERE subject=?',(identity['subject'],))['n'],1)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM google_session_proofs')['n'],1)

    def test_existing_owner_requires_explicit_matching_link(self):
        anonymous=Client(self.base); state,_=self.start(anonymous)
        owner_identity={'subject':'owner-google-sub','email':server.OWNER_ADMIN_EMAIL,'name':'Owner'}
        self.assertEqual(self.callback(anonymous,state,owner_identity)[0][0],409)
        self.assertIsNone(self.row('SELECT * FROM google_identities WHERE subject=?',(owner_identity['subject'],)))
        state,_=self.start(self.owner,link=True,csrf=self.owner.csrf('/account'))
        self.assertEqual(self.callback(self.owner,state,owner_identity)[0][0],303)
        state,_=self.start(anonymous)
        self.assertEqual(self.callback(anonymous,state,owner_identity)[0][0],303)
        self.assertEqual(anonymous.get('/admin/users')[0],200)
        self.assertEqual(self.row('SELECT COUNT(*) n FROM users WHERE lower(email)=lower(?)',(server.OWNER_ADMIN_EMAIL,))['n'],1)


if __name__=='__main__': unittest.main()
