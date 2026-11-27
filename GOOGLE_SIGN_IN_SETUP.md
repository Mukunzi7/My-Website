# 70Scholar: set up Sign in with Google

Google sign-in is optional. It stays **off and hidden** until the owner explicitly enables it and configures a valid Google web client and public HTTPS site URL. The existing email/password sign-in remains available. This setup has been tested with simulated Google responses, **not with a real Google account yet**.

**Do not paste a client secret, password, verification code, or screenshot containing one into chat, GitHub, or a public document.** Enter secrets directly into Render's private Environment settings. Google sign-in is separate from Brevo and does not set up account email delivery.

## 1. Create the Google project and consent screen

1. Open [Google Cloud Console](https://console.cloud.google.com/) and create or select a project you control.
2. Open **Google Auth Platform → Branding** (or the OAuth consent-screen setup shown in your console). Choose an **External** audience if students outside a single Google Workspace organization will use the app. Do not choose a personal-only project for a public multi-user site.
3. Enter `70Scholar` as the app name and your own support and developer contact email addresses. Supply truthful app and policy information. If prompted, the current public URLs are:
   - Homepage: `https://seven0scholar-7cjc.onrender.com/`
   - Privacy information: `https://seven0scholar-7cjc.onrender.com/trust`
4. Under **Data Access**, request only the identity scopes used by the app: `openid`, `email`, and `profile` (Google may display the email/profile scopes as `userinfo.email` and `userinfo.profile`). Do not add Gmail, Drive or other sensitive scopes for this feature.
5. Under **Audience**, add the Google accounts you intend to test, if the console offers a test-user list. Google controls whether verification, branding review, user warnings or publication is required. In particular, Google's audience documentation describes an exception for apps requesting only basic sign-in scopes, so **do not rely on Google Testing mode alone to keep other visitors out**. The app has its own temporary test allowlist below.

Google can require a verified authorized domain, a publicly accessible privacy policy and brand review. Search Console verification of the current Render site is useful but does not by itself guarantee OAuth approval. If Google rejects the shared Render domain or its branding, follow Google's instructions; a domain you own and can verify may be needed. Use a real terms-of-service page if Google requires one; do not invent a policy or claim approval prematurely.

## 2. Create a web client

1. In **Google Auth Platform → Clients**, choose **Create client → Web application**.
2. Name it something recognizable, such as `70Scholar web`.
3. Under **Authorized redirect URIs**, add this exact value, without a trailing slash:

   `https://seven0scholar-7cjc.onrender.com/auth/google/callback`

   Scheme, host, path, case and slash must match. If the real site URL changes, register the new exact callback in Google and set `APP_BASE_URL` to that new HTTPS site root in Render. The owner-only Admin page also displays the callback derived from the app's configured base URL. This server-side flow does not require a JavaScript origin.
4. Create the client. Google will show a **Client ID** and **Client secret**. Keep the secret private and use it only in Render. Do not email it or send it here.

## 3. Stage the configuration privately in Render

Open the existing **70Scholar web service → Environment**. Add or update these values directly there; do not remove the existing database, storage, Bird or other email settings:

| Variable | Value / purpose |
| --- | --- |
| `APP_BASE_URL` | `https://seven0scholar-7cjc.onrender.com` for the current site; no path or trailing slash. If not set, the app uses Render's trusted external URL. |
| `GOOGLE_CLIENT_ID` | Your Google **web** client ID. |
| `GOOGLE_CLIENT_SECRET` | Its secret, pasted privately in Render. |
| `GOOGLE_SIGNIN_ENABLED` | Set to `false` while staging; set to `true` only when ready to test. |
| `GOOGLE_SIGNIN_TEST_EMAILS` | For testing, enter exact Google email addresses you control or have permission to use, separated by commas, with no quotes or wildcard. Example: `owner@example.com,tester@example.com`. |

The test list is enforced by 70Scholar after Google verifies the identity, independent of Google's own Testing-mode behavior. Up to 100 exact addresses are accepted. A malformed list fails closed. While the list is present, others may see the button but their Google sign-in will be refused; existing password sign-in is unaffected. An empty or removed list means Google sign-in is **open to visitors**, not restricted to test users.

Save the staged settings. Then set `GOOGLE_SIGNIN_ENABLED=true` and save/redeploy. Render environment changes are read on app startup. The owner-only Admin page should say the feature is enabled for listed test emails. A detected configuration does **not** prove Google accepts it or that sign-in works.

## 4. Test using real accounts you control

No live Google flow has been verified yet. Keep the allowlist in place until all of these succeed:

1. In one browser, sign in to your existing owner account using your **70Scholar password**, then open **Account → Google sign-in** and use the Google button there. Select a Google account with the **same email** as your owner account. Linking is explicit; the app will not automatically merge an existing account just because emails match. Keep your password as a backup.
2. Sign out, then choose **Sign in with Google**. Confirm you return to your existing account and can open **Users** and **Admin**. Do not create a second owner account or share credentials with anyone.
3. If you have a separate test Google account you own or have permission to use, add its exact email to the test list and restart. In a private browser, use it to create a new account, check that it cannot access **Users** or **Admin**, and test signing out and back in. This creates a real test account in your production database; remove it through the existing owner controls only if appropriate and no protected records prevent deletion.
4. Check that a Google account *not* on the list is refused, that password login still works, and that blocking a test account prevents Google sign-in. Unblock only after your test. A blocked account's sessions are ended.
5. Check the displayed privacy information and Google's consent/branding requirements. Do not send or publish authorization codes, callback URLs containing query parameters, or logs with personal information.

If any check fails, set `GOOGLE_SIGNIN_ENABLED=false` and redeploy. This hides the button and stops **new** Google sign-ins; existing sessions may remain active until logout, expiration or an owner block. Use the owner's existing **Block** action to revoke a non-owner user's sessions if needed. Do not block the protected owner account.

## 5. Open it to visitors when ready

After successful real testing and any Google-required verification/publication, remove `GOOGLE_SIGNIN_TEST_EMAILS` (or make it empty) and redeploy. Leave the enable switch and client settings in place. Password login remains available. Google may impose its own account, Workspace, consent or verification restrictions, so public availability is not guaranteed by this switch alone.

For an existing account, connecting Google adds a sign-in method; it does not remove that account's existing local verification or owner-grant requirement. If the owner revokes a manual grant and the existing account's email is not independently verified, Google cannot bypass the revocation. A **new account created through Google** can use its Google sign-in independently of a manual grant; use **Block** to stop all sign-in methods. An email claim from Google is not recorded as independent 70Scholar email verification.

A user who originally joined through Google has no known 70Scholar password. They should never enter their Google password into the site's password form. To add a local password, independently verify their email and use **Forgot password** when account email delivery is working. This does not configure Brevo.

## Troubleshooting and security notes

- `redirect_uri_mismatch`: compare the exact callback with Google's web client and the `APP_BASE_URL` shown in the owner Admin page.
- Button missing: check `GOOGLE_SIGNIN_ENABLED=true`, both client settings, a valid public HTTPS root, and the test-list syntax; then restart. This diagnostic checks syntax, not Google connectivity.
- Existing email refused: sign in with the existing 70Scholar method and explicitly connect the matching Google account from **Account**. If that is impossible, contact the owner; the app does not silently merge identities.
- The implementation uses browser-bound, single-use state, nonce, PKCE and a maintained Google library for signature/issuer/audience/expiry checks. Google subject IDs identify linked accounts; access and refresh tokens are not stored. The application redacts callback queries in its own logs, but hosting proxies or other infrastructure may have separate access logs: restrict access and retention and check their redaction settings.
- Google-approved button artwork is included locally from [Google's branding asset bundle](https://developers.google.com/identity/branding-guidelines). Review current branding rules before publication.

Official references: [OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect), [OAuth clients](https://support.google.com/cloud/answer/15549257?hl=en), [OAuth audience and testing](https://support.google.com/cloud/answer/15549945?hl=en), and [branding requirements](https://support.google.com/cloud/answer/15549049?hl=en).
