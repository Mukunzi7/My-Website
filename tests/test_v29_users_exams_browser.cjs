/* Disposable local UI tests. Google authorization is intercepted, never sent. */
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = process.env.SCHOLAR_BROWSER_TEST_URL;
const userId = process.env.SCHOLAR_BROWSER_USER_ID;
if (!root || !['127.0.0.1','localhost','[::1]'].includes(new URL(root).hostname)) {
  throw new Error('Browser tests only permit a disposable local server.');
}
(async () => {
  // Prevent even redirected requests from reaching any real external host.
  const browser = await chromium.launch({headless:true,args:['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost']});
  try {
    for (const width of [320,390,768,1365]) {
      const context = await browser.newContext({viewport:{width,height:900},reducedMotion:'reduce'});
      let googleCode = 'browser-student-code';
      let externalAttempts = 0;
      await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        // Intercept the *local* response before Chromium can follow its Google redirect.
        // Playwright does not route each redirected request separately.
        if (url.origin === root && ['/auth/google/start','/account/google/connect'].includes(url.pathname)) {
          const response = await route.fetch({maxRedirects:0});
          const headers = response.headers();
          if (response.status()===303 && (headers.location||'').startsWith('https://accounts.google.com/')) {
            const destination = new URL(headers.location);
            assert.equal(destination.pathname,'/o/oauth2/v2/auth');
            assert.equal(destination.searchParams.get('redirect_uri'),'https://70scholar.example.com/auth/google/callback');
            assert.equal(destination.searchParams.get('code_challenge_method'),'S256');
            assert.ok(destination.searchParams.get('nonce')); assert.ok(destination.searchParams.get('state'));
            const params = new URLSearchParams({state:destination.searchParams.get('state'),code:googleCode});
            headers.location=root+'/auth/google/callback?'+params.toString();
          }
          return route.fulfill({response,headers});
        }
        if (url.origin === root) return route.continue();
        if (route.request().resourceType()==='document') externalAttempts++;
        return route.abort();
      });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', err => errors.push(err.message));
      const noOverflow = async label => {
        const size = await page.evaluate(() => ({viewport:innerWidth, content:document.documentElement.scrollWidth,
          offenders:Array.from(document.querySelectorAll('body *')).filter(el => {
            const r=el.getBoundingClientRect(); return r.width && r.right > innerWidth+1 && !el.closest('.top-nav');
          }).slice(0,10).map(el => ({tag:el.tagName, cls:el.className, right:Math.round(el.getBoundingClientRect().right), text:(el.innerText||'').slice(0,65)}))}));
        assert.ok(size.content <= size.viewport+1, `${label} overflow at ${width}: ${JSON.stringify(size)}`);
      };
      for (const path of ['/login','/signup']) {
        await page.goto(root+path);
        const button=page.getByRole('link',{name:'Sign in with Google'});
        assert.ok(await button.isVisible());
        assert.ok(await button.locator('img').evaluate(el => el.complete && el.naturalWidth>0));
        await noOverflow(path);
      }
      await page.goto(root+'/login');
      await page.locator('input[name=email]').fill('honoremukunzi6@gmail.com');
      await page.locator('#login-password').fill('TestOwnerPassword123!');
      await page.locator('form[action="/login"] button[type=submit]').click();
      await page.waitForURL('**/dashboard');
      const navUsers=page.locator('.top-nav').getByRole('link',{name:'Users',exact:true});
      assert.equal(await navUsers.count(),1);
      if (width<=700) {
        const box=await navUsers.boundingBox();
        assert.ok(box && box.x>=0 && box.x+box.width<=width,'Users should be visible in the mobile owner menu');
      }
      await page.goto(root+'/admin/users');
      assert.ok(await page.getByText('Maya Browser Learner',{exact:true}).isVisible());
      const photoSelector=`img[src^="/uploads/profiles/user-${userId}-"]`;
      await page.locator(photoSelector).scrollIntoViewIfNeeded();
      await page.waitForFunction(selector => {
        const image=document.querySelector(selector); return image && image.complete && image.naturalWidth>0;
      },photoSelector,{timeout:6000});
      await noOverflow('users directory');
      if (width===390 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR+'/v29-users-390.png',fullPage:true});
      } else if (width===1365 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR+'/v29-users-1365.png'});
      }
      await page.getByRole('link',{name:'Maya Browser Learner'}).click();
      await page.waitForURL('**/admin/user?id='+userId);
      for (const value of ['browser-learner@example.test','+250 788 555 555','Physics','Secondary']) {
        assert.ok(await page.getByText(value,{exact:true}).isVisible(),value);
      }
      await noOverflow('user profile');
      if (width===390 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR+'/v29-profile-390.png',fullPage:true});
      }
      await page.getByRole('link',{name:'Manage this account'}).click();
      await page.waitForURL('**/admin?users_page=*');
      assert.equal(await page.locator('#user-'+userId).count(),1);
      assert.ok(await page.locator('#user-'+userId).getByRole('button',{name:'Block',exact:true}).count());
      await noOverflow('admin');
      await page.goto(root+'/exams');
      assert.equal(await page.getByRole('link',{name:'Visit official exam site'}).count(),8);
      assert.equal(await page.locator('form[action="/course/enrol"]').count(),0);
      for (const href of await page.getByRole('link',{name:'Visit official exam site'}).evaluateAll(els=>els.map(el=>el.href))) {
        assert.equal(new URL(href).protocol,'https:');
      }
      await noOverflow('official exam links');
      if (width===390 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR+'/v29-exams-390.png',fullPage:true});
      }
      await page.goto(root+'/account');
      const link=page.getByRole('button',{name:'Sign in with Google to connect your account'});
      if (await link.count()) {
        googleCode='browser-owner-code';
        await link.click();
        await page.waitForURL('**/account?google=linked',{timeout:6000}).catch(err => {
          console.error('Link navigation ended at:',page.url()); throw err;
        });
      }
      assert.ok(await page.getByText('A Google account is connected.',{exact:false}).isVisible());
      await noOverflow('account settings');
      await page.locator('form[action="/logout"] button').click();
      await page.goto(root+'/login');
      googleCode='browser-owner-code';
      await page.getByRole('link',{name:'Sign in with Google'}).click();
      await page.waitForURL('**/dashboard');
      assert.equal((await page.goto(root+'/admin/users')).status(),200);
      await page.locator('form[action="/logout"] button').click();
      await page.goto(root+'/login');
      googleCode='browser-student-code';
      await page.getByRole('link',{name:'Sign in with Google'}).click();
      await page.waitForURL('**/dashboard');
      assert.ok(await page.getByText('Signed in with Google',{exact:false}).isVisible());
      assert.equal(await page.locator('.top-nav').getByRole('link',{name:'Users',exact:true}).count(),0);
      assert.equal((await page.goto(root+'/admin/users')).status(),403);
      assert.equal((await page.goto(root+'/admin/user?id='+userId)).status(),403);
      assert.equal(externalAttempts,0); assert.deepEqual(errors,[]);
      console.log(`PASS v29 width ${width}: owner-only users, profiles/photos, exam links, Google UI with synthetic callback`);
      await context.close();
    }
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
