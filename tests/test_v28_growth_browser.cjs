/* Real-browser UI checks. The server and all data are local and disposable. */
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const root = process.env.SCHOLAR_BROWSER_TEST_URL;
if (!root || !['127.0.0.1','localhost','[::1]'].includes(new URL(root).hostname)) {
  throw new Error('Browser tests only allow a disposable loopback server.');
}

(async () => {
  const browser = await chromium.launch({headless:true});
  try {
    for (const width of [320,390,768,1365]) {
      const context = await browser.newContext({viewport:{width,height:860},reducedMotion:'reduce'});
      await context.route('**/*', route => route.request().url().startsWith(root + '/') ? route.continue() : route.abort());
      const page = await context.newPage();
      const errors = []; let slideRequests = 0;
      page.on('pageerror', err => errors.push(err.message));
      page.on('request', req => { if (/\/static\/images\/slides\/|\/slide-image\?/.test(req.url())) slideRequests++; });
      const noOverflow = async label => {
        const size = await page.evaluate(() => ({viewport:innerWidth, content:document.documentElement.scrollWidth,
          scrollX, header:(()=>{const e=document.querySelector('.site-header'),r=e.getBoundingClientRect();return {left:r.left,right:r.right,client:e.clientWidth,scroll:e.scrollWidth}})(),
          nav:(()=>{const e=document.querySelector('.top-nav'),r=e.getBoundingClientRect();return {left:r.left,right:r.right,client:e.clientWidth,scroll:e.scrollWidth,scrollLeft:e.scrollLeft}})(),
          offenders:Array.from(document.querySelectorAll('body *')).filter(el => {
            const r=el.getBoundingClientRect(); return r.width && r.right > innerWidth + 1 && !el.closest('.top-nav');
          }).slice(0,12).map(el => ({tag:el.tagName, cls:el.className, right:Math.round(el.getBoundingClientRect().right), text:(el.innerText || '').slice(0,80)}))}));
        assert.ok(size.content <= size.viewport + 1, `${label} horizontal overflow at ${width}: ${JSON.stringify(size)}`);
      };
      await page.goto(root + '/', {waitUntil:'load'});
      assert.match(await page.title(), /Scholarships, Competitions/);
      assert.equal(await page.locator('.hero-background').count(),1);
      assert.ok(await page.locator('.hero-background').evaluate(el => el.complete && el.naturalWidth > 0));
      assert.equal(await page.locator('.hero-logo').count(),1);
      assert.ok(slideRequests < 3, `Slideshow loaded too many images before scrolling at ${width}: ${slideRequests}`);
      assert.equal(await page.locator('#slideshow').count(),1);
      if (width <= 700) assert.ok(await page.locator('.mobile-nav-hint').isVisible());
      await noOverflow('homepage');
      if (width === 390 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR + '/v28-home-390.png',fullPage:true});
      } else if (width === 1365 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR + '/v28-home-1365.png'});
      }
      await page.locator('#slideshow').scrollIntoViewIfNeeded();
      await page.getByRole('button',{name:'Next photo'}).click();
      assert.equal(await page.locator('#slideCurrent').innerText(),'2');
      assert.equal(await page.locator('.slide.is-active').getAttribute('aria-hidden'),'false');
      assert.equal(await page.locator('.slide[aria-hidden="false"]').count(),1);
      await page.getByRole('button',{name:'Previous photo'}).click();
      assert.equal(await page.locator('#slideCurrent').innerText(),'1');
      assert.ok(slideRequests <= 4, `Slideshow should load just viewed/next photos at ${width}: ${slideRequests}`);
      await page.goto(root + '/guides/scholarships');
      assert.equal(await page.getByRole('heading',{name:'How to find and prepare for scholarships'}).count(),1);
      assert.ok(await page.getByRole('link',{name:'← All student guides'}).isVisible());
      await noOverflow('guide');
      await page.goto(root + '/trust');
      assert.ok(await page.getByText('No student stories have been shared yet.').isVisible());
      await noOverflow('trust');
      await page.goto(root + '/opportunities');
      await page.waitForURL('**/login?next=**');
      await page.locator('input[name=email]').fill('honoremukunzi6@gmail.com');
      await page.locator('#login-password').fill('TestOwnerPassword123!');
      await page.locator('form[action="/login"] button[type=submit]').click();
      await page.waitForURL('**/opportunities');
      const filter = page.locator('form[action="/opportunities"]');
      await filter.locator('[name=q]').fill('V28 Browser');
      await filter.locator('[name=country]').fill('Rwanda');
      await filter.locator('[name=level]').fill('Secondary');
      await filter.locator('[name=deadline]').selectOption('next30');
      await filter.getByRole('button',{name:'Filter'}).click();
      await page.waitForURL(url => url.pathname==='/opportunities' && url.searchParams.get('q')==='V28 Browser');
      await page.waitForLoadState('load');
      const scholarship = page.locator('.listing-card').filter({hasText:'V28 Browser Scholarship'});
      await scholarship.waitFor({state:'visible'});
      assert.equal(await scholarship.count(),1);
      assert.equal(await page.locator('.listing-card').filter({hasText:'V28 Browser Physics Competition'}).count(),0);
      await noOverflow('filtered listings');
      await scholarship.getByRole('button',{name:'Save',exact:true}).click();
      assert.equal(new URL(page.url()).searchParams.get('country'),'Rwanda');
      assert.equal(await page.locator('.listing-card').filter({hasText:'V28 Browser Scholarship'}).getByRole('button',{name:'Saved ✓'}).count(),1);
      await page.goto(root + '/tracker');
      const tracked = page.locator('.tracker-item').filter({hasText:'V28 Browser Scholarship'});
      assert.equal(await tracked.count(),1);
      await tracked.locator('select[name=status]').selectOption('preparing');
      await tracked.locator('select[name=reminder_days]').selectOption('7');
      await tracked.getByRole('button',{name:'Update tracker'}).click();
      await page.waitForURL('**/tracker?updated=1');
      assert.ok(await page.getByText('Listed date is in 4 days (UTC)',{exact:false}).isVisible());
      assert.ok(await page.getByText('They are not emails, texts or push notifications.',{exact:false}).isVisible());
      await noOverflow('tracker');
      if (width === 390 && process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR) {
        await page.screenshot({path:process.env.SCHOLAR_BROWSER_SCREENSHOT_DIR + '/v28-tracker-390.png',fullPage:true});
      }
      await page.goto(root + '/dashboard');
      assert.ok(await page.getByText('Listed date is in 4 days (UTC)',{exact:false}).isVisible());
      await noOverflow('dashboard');
      await page.goto(root + '/competitions?q=V28+Browser');
      assert.equal(await page.locator('.listing-card').filter({hasText:'V28 Browser Physics Competition'}).count(),1);
      assert.equal(await page.locator('.listing-card').filter({hasText:'V28 Browser Scholarship'}).count(),0);
      await noOverflow('competitions');
      await page.goto(root + '/admin/opportunities?q=V28+Browser+Scholarship');
      const review = page.locator('.admin-check-card').filter({hasText:'V28 Browser Scholarship'});
      assert.equal(await review.count(),1);
      await review.locator('select[name=availability]').selectOption('closed');
      await review.locator('input[name=confirmed]').check();
      await review.getByRole('button',{name:'Save checked listing'}).click();
      await page.waitForURL('**/admin/opportunities?*');
      assert.ok(await page.getByText('Listing check recorded.').isVisible());
      await noOverflow('owner review');
      await page.goto(root + '/dashboard');
      assert.ok(await page.getByText('No deadline reminders are due right now.').isVisible());
      assert.ok(await page.getByText('Marked closed at last check — verify').isVisible());
      await page.goto(root + '/admin/opportunities?q=V28+Browser+Scholarship');
      await page.locator('.admin-check-card select[name=availability]').selectOption('unknown');
      await page.locator('.admin-check-card input[name=confirmed]').check();
      await page.locator('.admin-check-card').getByRole('button',{name:'Save checked listing'}).click();
      await page.goto(root + '/tracker');
      await page.locator('.tracker-item').filter({hasText:'V28 Browser Scholarship'}).getByRole('button',{name:'Remove saved item'}).click();
      assert.equal(await page.locator('.tracker-item').filter({hasText:'V28 Browser Scholarship'}).count(),0);
      assert.deepEqual(errors,[]);
      console.log(`PASS v28 width ${width}: public pages, layout, slideshow, filters, private tracker, reminders and owner review`);
      await context.close();
    }
    for (const reduced of [false,true]) {
      const context = await browser.newContext({viewport:{width:390,height:860},reducedMotion:reduced ? 'reduce' : 'no-preference'});
      await context.route('**/*', route => route.request().url().startsWith(root + '/') ? route.continue() : route.abort());
      const page = await context.newPage();
      await page.clock.install();
      await page.goto(root + '/', {waitUntil:'load'});
      await page.clock.fastForward(6000);
      assert.equal(await page.locator('#slideCurrent').innerText(),'1', 'slideshow should not advance while offscreen');
      await page.locator('#slideshow').scrollIntoViewIfNeeded();
      await page.waitForFunction(() => !document.querySelector('.slide[data-index="1"] img').hasAttribute('data-src'));
      await page.clock.fastForward(6000);
      assert.equal(await page.locator('#slideCurrent').innerText(), reduced ? '1' : '2');
      await page.evaluate(async () => {
        const imgs = Array.from(document.querySelectorAll('.slide img')).filter(img => !img.src.startsWith('data:'));
        await Promise.all(imgs.map(img => img.decode().catch(() => {})));
      });
      await context.close();
    }
    console.log('PASS v28 slideshow pauses offscreen and respects reduced-motion preferences');
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exit(1); });
