# 70Scholar v29 feature guide

## Discovery and homepage

- The opening hero uses the owner-supplied group photo as its background, with a dark
  overlay for readability. The owner's Seven Scholars emblem replaces the large homepage
  wordmark and appears in the header, footer and favicon; the platform name remains
  70Scholar. The owner can add or remove any slideshow photo under **Admin → Slideshow photos**.
  New images appear first; the empty slideshow is hidden. The old cursor-following
  descriptions are removed.
- The long-scroll homepage retains its headline and rotating slideshow but removes the
  seven-photo static gallery. Listing and programme details are accessible only after an
  authorized sign-in; the public teaser does not expose them. Slideshow pictures load as
  needed, and rotation pauses offscreen and for reduced-motion preferences.
- Featured programmes, searchable opportunities, pre-university course outlines, bookmarks,
  helpline and profile/avatar remain. The exam page links directly to named official providers;
  it does not register students or create an exam-prep item in their dashboard. Generic
  aptitude tests direct students to the relevant organiser. Check dates, fees and eligibility
  on the official sites.
- Community members can submit an opportunity manually or by link; the owner reviews it.
  Link previews reject non-public addresses and pin each outbound connection to a checked IP,
  including redirects. A host firewall is still recommended.
- `/guides` and its three student guides are public, as is `/trust`. The public sitemap
  lists these pages alongside the homepage, signup and login; it excludes private areas.
  The homepage has a descriptive title and social-sharing image. Search engines and social
  apps decide independently when to refresh their results or previews; ranking is not guaranteed.

## Listings, reviews and private planning

- Opportunities and competitions remain separate and require sign-in. Search can filter
  country, education level and listed deadline. Country/level filters match listing text,
  including some common level synonyms, not a student's actual eligibility. A future listed
  date is not proof that applications are open.
- In **Admin → Content → Check listing dates**, the owner can open the current organiser
  source, update its URL, deadline and summary, choose its status at that time, and confirm
  the check. Only then is a check time recorded. Existing entries have no invented check
  date, and a changed URL or date invalidates the old review display. An old date is flagged
  as past; a missing or ambiguous date is unconfirmed. Students must still verify current
  dates, exact times, time zones, eligibility, costs and whether a source is official.
- Existing saved bookmarks appear in **Dashboard → Application tracker** without copying or
  deleting them. Each user can privately choose Saved, Preparing, Applied or Awaiting decision.
  An optional reminder appears on the dashboard and tracker only while visiting the site
  during the chosen window before a clear listed date (UTC). Reminders pause after applying,
  when the owner last marked the listing closed, or when no single date is known. No emails,
  texts, push notifications or guaranteed delivery are provided. Removing a saved item also
  removes its tracker entry and reminder.
- **Admin → Content → Student stories** publishes only owner-attested, genuine, anonymous
  stories with permission, including required guardian consent for minors. Nothing is seeded
  or fabricated. The owner must exclude identifying information; automatic checks cannot
  detect every name or sensitive detail. Removing a story cannot recall copies already shared.

## Project submissions and review

`/workspace` offers a guided four-step flow and a full-form alternative. Without JavaScript
all fields are available. Drafts remain private. The owner must explicitly review the entire
project and all uploaded files before approving publication. Every edit and every upload to
an approved project sends it back to review. Approval includes a version check so edits made
after a review screen was opened cannot accidentally be approved.

The marketplace uses generic project and community labels. Public text has conservative
redaction for contact patterns and known registered full names. Legacy messages are hidden
until reviewed. **Text scanning cannot reliably identify every name, every obfuscation, or
private details in files.** Admins must inspect the full text and every attachment, and
reject unsafe material.

## Accounts and moderation

Email/password registration requires a private name, email and password; phone, account-type,
career and education fields are optional. The separate `/admin/users` directory and individual
profiles are available only to the owner, with links to existing admin controls. Other users
see pseudonymous project and message views. Email verification is real token-based; an
unconfigured or broken provider never silently verifies a user. The owner may grant access
separately.

Optional Google sign-in is hidden until the owner sets up a Google web client privately and
explicitly enables it; see `GOOGLE_SIGN_IN_SETUP.md`. A temporary test-email allowlist is
available. No real Google flow has yet been confirmed. Existing accounts are not merged by
email; the signed-in account holder must connect a matching Google account. Their existing
verification or owner-grant requirement remains in force. A new Google-created account can
sign in with Google without an owner grant, but this does not mark its email independently
verified by 70Scholar. Blocking ends sessions and prevents both sign-in methods.

The admin dashboard reports total users, users active in the last seven days, unverified
emails, pending access, blocked accounts, project reviews and message flags. The owner can
manage users, block/unblock accounts, review suppressed messages and add blocked phrases.
Privacy/contact rules and harassment/threat checks remain enabled. Offending messages are
suppressed and the account is blocked with sessions revoked. These checks can miss details
or produce false positives, so review and an appeal through the helpline are important.

## Owner-directed project funding

The admin enters an HTTPS payment link belonging to the owner. Without it, funding is
unavailable. Support starts as pending; a browser return cannot mark it paid. The owner can
manually confirm a payment after inspecting their provider account and can record a separate
transfer already made outside the website. There is no automated collection, proof of
settlement, escrow, fee split, or disbursement. See `PAYMENTS.md`.

## Upgrade and persistence

The v19 slideshow migration seeds bundled photos once and retains owner removals across
normal restarts while the configured database persists. Uploaded photos are resized and
stripped of metadata; a configured private object bucket stores new uploads. The current
Render deployment uses PostgreSQL and a private bucket; keep independent backups. The v28
planning/review tables and v29 Google identity/state/session-proof tables are additive and do
not replace accounts or bookmarks.

On first v18 startup, v17 public projects return to review, legacy messages are withheld,
legacy `paid_demo` entries become unverified, and unproven email verification is cleared.
The migration is one-time and preserves the underlying records. On an ephemeral Render
filesystem, a deployment can erase the database and files altogether; back up first and use
persistent storage. Verify `/version` after deployment.
