# 70Scholar: Railway test setup

## Current status

- The existing Render site and its live Supabase project have not been changed by this preparation.
- This safety preparation is **local only**. It has not been pushed to GitHub or deployed to Railway.
- The current Railway preview may be using temporary local storage. Do not use real passwords, accounts, personal details or private uploads in that preview. Its data may disappear on restart or redeploy.
- A successful deployment or public homepage does not verify the database, private-file privacy, account emails, Google sign-in or the Free-plan usage allowance.

## What the local safety changes do

When Railway's runtime variables identify a Railway deployment, the prepared build refuses to start unless:

1. A `DATABASE_URL` is provided, so it cannot silently create a temporary local database.
2. `APP_BASE_URL` is explicitly set to a syntactically valid, public HTTPS site root.
3. All three Supabase private-storage settings are present, and the bucket verifies as private before the database is initialized.

The existing Render and local-development behavior is retained. The owner-facing email diagnostics warn that Railway Trial, Free and Hobby block direct SMTP; an HTTPS email API and a verified sender still need their own setup and testing.

These checks cannot tell whether credentials belong to a **test** project or the real project. They do not prove the destination URL is owned by the operator, email delivery works, storage access controls are correct for all users, or that the deployment is suitable for real data.

## Safe test plan — approval and a separate project required

1. **Keep Render running. Do not copy production database or storage credentials into Railway for the test.** The app initializes tables and background workers on startup, so connecting two copies to the same production project can change data or duplicate background work.
2. After permission is given, use a separate free Supabase **test project** and a separate private bucket. Check your account's Free-plan quota before creating anything. Do not upgrade or add payment details for this test. Use only synthetic test records and files. The application seeds its built-in owner email identity; use a different, test-only administrator password.
3. After permission is given, publish this preparation to a **separate GitHub branch**, and change only the Railway test service to that branch. Do not push it to `main` or change the Render service as part of testing. Confirm that selecting a branch or changing variables will stage/redeploy the Railway preview.
4. In the Railway service's **Variables** screen, enter the following directly and privately. **Never paste values into chat, source code, logs, screenshots or a GitHub repository.** Stage the variables together and deploy only after the test project and bucket are ready:
   - `DATABASE_URL`: the isolated test project's PostgreSQL connection string. Railway trial network restrictions and IP compatibility may affect connectivity; test it. Never use the production connection string here.
   - `SUPABASE_URL`: the isolated test project URL.
   - `SUPABASE_SECRET_KEY`: a server-only secret for the isolated test project.
   - `SUPABASE_STORAGE_BUCKET`: the separate bucket's name, after confirming it is private.
   - `APP_BASE_URL`: the Railway test site's public HTTPS root, for example `https://web-production-8e8a6589.up.railway.app`.
   - `ADMIN_PASSWORD`: a unique, strong **test-only** owner password. Do not reuse the live password. Keep Google sign-in and email providers disabled until independently configured for a test.
5. Deploy the test branch; check `/version` for `railway-safety-test-v1`, test phone access, and verify the isolated database, private bucket, owner-only pages and sample uploads. Exercise email only with an approved test sender and recipient; no real email or Google sign-in is assumed to work.
6. Before any real cutover, recommend a complete database and private-files backup; verify it. Plan a controlled switchover, background-job ownership, account URLs, email, search verification, and keep-awake monitoring. Connecting production or replacing Render needs separate approval.

## Free-plan caveats

Railway currently starts new accounts on a limited trial; after the trial ends, the service stops until the Free plan is selected and the service is redeployed, or a paid plan is chosen. Confirm the current terms and allowance in the Railway dashboard. The Free service can sleep, stops when its usage allowance is exhausted, and background work stops while asleep. The app's periodic database polling may instead keep it awake and consume the allowance, so always-on operation is not guaranteed. Supabase's free plan has separate quotas and inactivity limits.
