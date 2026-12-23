# 70Scholar: live Railway handover

## Purpose and status

Railway is the intended live host. Keep the existing Supabase database and private bucket; **do not create a separate Supabase project or copy data into a second database**. The existing Render service is a temporary fallback only. Do not delete or suspend it until the Railway service is ready and the owner approves that step.

The currently public Railway preview was deployed without owner-added database settings and may be using a temporary database. Do not put real passwords or private files into it before the handover. Publishing this branch alone does **not** configure or deploy Railway.

Recommend a full independent backup of the database **and** private objects before connecting the live database; the earlier public-photo ZIP is not such a backup. The owner previously approved proceeding without a full backup. A live app startup initializes schema and can write to the real database, so a rollback of code does not roll back data changes.

## Safeguards in this branch

The Railway build refuses to start without a database URL, an explicitly configured public HTTPS site root, an explicit background-worker choice, and a complete, verified private bucket. Before initialization it performs a **read-only** check for the existing 70Scholar owner and core tables; it refuses to create a new empty database if they are missing. Hosted account cookies are marked Secure. These checks cannot prove that the supplied credentials belong to the intended project, that login or email work, or that the data is backed up.

During the transition, set `BACKGROUND_WORKERS_ENABLED=false` on Railway while Render is still running. This prevents this Railway process from starting its auto-sync and private-storage cleanup workers. It does **not** prevent normal website writes, startup initialization, or guarantee exactly-once background work during later redeploys or across replicas. Those workers must be enabled on Railway once Render is stopped, otherwise cleanup and automatic synchronization will not run.

## Handover sequence

1. Keep the existing Render service running while configuring Railway. The host being moved is the app, not Supabase; do not suspend, reset, delete or replace the Supabase project, bucket, database password or API keys.
2. In the Railway web service settings, select the prepared `railway-live` GitHub branch and stage it. In **Variables**, stage the required settings together before deploying. If your dashboard applies a change immediately instead of staging it, stop and review before proceeding; an incompletely configured safety build intentionally refuses to start.
3. Copy the **values privately** from the existing 70Scholar Render service's Environment screen into the corresponding Railway Variables. Never paste passwords, connection strings or keys into chat, screenshots, GitHub, logs or a public issue. If a value cannot be retrieved, stop and ask for help rather than resetting a production password.
   - `DATABASE_URL` — the existing live Supabase PostgreSQL connection string. The **session pooler** on port 5432 is normally appropriate for an IPv4-only persistent backend. Copy the current value if it is already working; do not reset the database password. A direct Supabase connection may require enabling Railway outbound IPv6.
   - `SUPABASE_URL` — the existing Supabase project URL, from the same project as the database.
   - `SUPABASE_SECRET_KEY` — the existing server-only private-storage key.
   - `SUPABASE_STORAGE_BUCKET` — the existing **private** bucket name.
   - `APP_BASE_URL` — `https://web-production-8e8a6589.up.railway.app` (no path).
   - `BACKGROUND_WORKERS_ENABLED` — `false` while Render is still running.
4. Review other existing configuration separately: admin and email settings, plus Google sign-in if previously enabled. Do not invent a new `ADMIN_PASSWORD` or copy a test password: the existing owner login is in the database; if Render has this setting, copy it unchanged. Railway Trial/Free/Hobby block direct SMTP; an HTTPS email provider and verified sender may be required. Do not trigger real email tests without approval. Do not copy Render-provided system variables such as `RENDER` or `RENDER_EXTERNAL_URL`. The new domain may require updated Google OAuth callbacks. Stage a Railway healthcheck path of `/version` so a failed startup does not replace a previously healthy deployment; this is only a startup gate, not an ongoing database or private-file check.
5. Apply the staged changes only when the owner is ready for the production cutover. The app will connect to and initialize the **live** database. Confirm Railway is healthy, the `/version` marker says `railway-live-handover-v1`, and the actual phone loads the HTTPS site. Verify existing data, owner login, owner-only pages and private-file permissions carefully; do not claim email or Google sign-in works without separately checking.
6. Once the Railway site and privacy checks are satisfactory and the owner approves, stop the Render web service without deleting Supabase. Then set `BACKGROUND_WORKERS_ENABLED=true` in Railway and deploy that change. Check that the workers start. If this step is missed, storage cleanup and auto-sync remain disabled.
7. Review the Supabase keep-awake job, sitemap submission, site ownership verification, OAuth callback URLs and email links for the new domain. Existing sessions are host-scoped, so users may need to sign in again.

If Railway fails, do not delete data or reset credentials. Leave Render available as a fallback and troubleshoot using redacted logs. A rollback to the earlier Railway deployment may restore its temporary, non-live database, so never mistake it for a successful cutover. This branch remains separate from `main`; future commits to `main` will not automatically update a Railway service linked to `railway-live`.

## Free plan

The screenshot currently shows a Railway Trial, not the ongoing Free plan. Railway's documentation says the service stops when the trial expires or its grant is exhausted; select Free and redeploy or upgrade. Confirm actual account terms in the dashboard. On Free, a service may sleep and can stop when the usage allowance is spent. Once enabled, 70Scholar's periodic database checks may keep it awake and consume that allowance; background work also stops during sleep. Supabase has separate Free-plan limits. Availability for a whole month is not guaranteed.
