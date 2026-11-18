> **v18 note:** New private uploads are not offloaded to Cloudinary. See `CLOUD_UPLOADS.md` and `RENDER_DEPLOY.md` for current storage and backup guidance.

# Domains, Google Search, and deployment for 70Scholar

## 1. Choosing a domain

The brand is **70Scholar** (see `BRAND_RENAME.md`). Check availability and trademarks for
names like:

```text
70scholar.com
70scholar.app
70scholar.rw
70scholar.co
70scholar.africa
70scholar.org
```

You do not need a domain to start. Deploy to Render first and use the free URL
`https://seven0scholar-7cjc.onrender.com`, then add a custom domain later.

---

## 2. Deploy first

Follow `RENDER_DEPLOY.md`. Set `APP_BASE_URL` to the URL you will actually use, because
verification emails and `sitemap.xml` are generated from it.

---

## 3. Connecting a custom domain on Render

1. Render dashboard → your `70scholar` service → **Settings** → **Custom Domains**.
2. Click **Add Custom Domain** and enter e.g. `www.70scholar.com`.
3. Render shows the DNS records to add at your registrar:
   - usually a **CNAME** for `www` pointing at `70scholar.onrender.com`
   - and/or an **A record** for the apex domain
4. Add the records, wait for DNS propagation (minutes to a few hours), then click **Verify**.
5. Render provisions a free Let's Encrypt TLS certificate automatically. Always force HTTPS.
6. Update `APP_BASE_URL=https://www.70scholar.com` in Environment and redeploy.
7. Open `https://www.70scholar.com/sitemap.xml` — URLs must now use your real domain.

---

## 4. Google Search Console for the existing Render URL

1. Open <https://search.google.com/search-console> and use the Google account that requested
   your verification file. Select **Add property → URL prefix**, and enter exactly
   `https://seven0scholar-7cjc.onrender.com/`. Do not choose Domain verification or add DNS
   records to Render's domain: you do not control its DNS. If the property is already verified,
   select it instead of adding it again.
2. If Google asks for ownership verification using an HTML file, the previously supplied file
   is publicly available at
   <https://seven0scholar-7cjc.onrender.com/googleea85c8724f1d2440.html>. It works only for
   the Google account and file Google assigned. Choose HTML file verification and click
   **Verify**; the file being reachable does not itself prove Google has verified the account.
3. In **Sitemaps**, submit `https://seven0scholar-7cjc.onrender.com/sitemap.xml`.
4. In **URL inspection**, enter `https://seven0scholar-7cjc.onrender.com/`. Check the indexed
   status; use **Test live URL**, and if it is available, **Request indexing**. Check the page
   indexing report for Google's actual reason if it is not indexed.

The homepage has no `noindex` rule. `robots.txt` allows crawling and advertises the full
sitemap URL. The sitemap and robots URL are generated from the configured site root
(`APP_BASE_URL`, or Render's `RENDER_EXTERNAL_URL`); they never trust the request Host.
Google may take days or weeks to crawl and does not guarantee indexing. The Search Console
live test checks current availability; the indexed report may describe an older crawl. Free
Render instances sleep after inactivity and can be slow to wake, which may cause intermittent
fetch problems; inspect the live test and crawl reports. No custom domain is required merely
to request indexing of this URL.

Protected sections, including competitions and opportunities, require login; Google cannot
crawl their contents while they remain private. Do not remove account gates or expose private
records to make them indexable. If discovery is needed, create separately reviewed public
summaries rather than weakening account or data protections.

---

## 5. Google Cloud Run alternative

```bash
gcloud run deploy 70scholar \
  --source . \
  --region europe-west1 \
  --allow-unauthenticated \
  --port 8080 \
  --set-env-vars HOST=0.0.0.0,PORT=8080,APP_BASE_URL=https://YOUR-PUBLIC-URL,ADMIN_EMAIL=you@example.com,ADMIN_PASSWORD=YourStrongPassword123
```

Cloud Run → **Manage Custom Domains** → add and verify your domain → update DNS → set
`APP_BASE_URL` → redeploy.

---

## 6. Connecting GitHub

```bash
git clone https://github.com/Mukunzi7/My-Website.git
cd My-Website
git add .
git commit -m "Update 70Scholar"
git push origin main
```

Render (or Cloud Build) then deploys automatically from `main`. Never commit `.env`, database
files, `mail_outbox.log`, or API keys — see `GITHUB_GUIDE.md`.

---

## 7. Production warning

For a serious public launch, move off local SQLite and local uploads:

- Database: Render PostgreSQL, Supabase, Neon, or Cloud SQL (`database_postgresql.sql`,
  `POSTGRESQL_SETUP.md`)
- Files: Cloudinary, Google Cloud Storage, S3, or Cloudflare R2 (`CLOUD_UPLOADS.md`)
- Backups: schedule a database backup regardless of which option you choose
