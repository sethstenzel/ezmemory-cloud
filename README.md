# ezmemory 🧠 — hosted at [ezmemory.cloud](https://ezmemory.cloud)

A note-taking and spaced-repetition study service. Users take outline-style notes,
turn any bullet into a flashcard with inline syntax, and practice with a
spaced-repetition queue. **Currently free for everyone** — paid plans (monthly,
yearly, lifetime) come later.

Built with **Django** (backend), **htmx** + **Alpine.js** (frontend, vendored locally —
no CDN dependencies), and SQLite for storage. Push notifications are built in via
Web Push/VAPID — no third-party notification service.

See [app_features.md](app_features.md) for the full feature requirements list.

## Quick start (Windows)

`run.ps1` wraps the whole local loop — dependency sync, migrations, and the dev server:

```powershell
.\run.ps1                 # sync, migrate, serve on http://localhost:8888
.\run.ps1 sandbox -Open   # same, against a throwaway copy of db.sqlite3
.\run.ps1 test            # run the test suite
.\run.ps1 help            # every command and option
```

`sandbox` is the safe mode for experiments: it copies `db.sqlite3` into
`.sandbox/` and points `EZMEMORY_DB_PATH` there, so nothing you do touches real data.

## Quick start (uv)

```bash
uv sync                      # create the venv and install dependencies
uv run manage.py migrate
uv run manage.py seed        # default admin user + welcome notes + tutorials + blog
uv run manage.py runserver           # http://localhost:8888
# uv run manage.py runserver 0.0.0.0:8888   # reachable from the network
```

Then open http://localhost:8888 and sign in with the seeded account:

- **Username:** `sethcstenzel`
- **Password:** printed once by `seed`, or set your own in `EZMEMORY_ADMIN_PASSWORD` before running it

Users create their own accounts at `/signup/` (username + email + password).

<details>
<summary>Without uv (plain pip)</summary>

```bash
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt      # Windows
# .venv/bin/pip install -r requirements.txt        # Linux/macOS
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py seed
.venv\Scripts\python manage.py runserver 0.0.0.0:8888
```
</details>

## Using the app

| Where | What |
| ----- | ---- |
| **Today** | Auto-created daily note for quick capture |
| **All Documents** | Documents and topics (nestable; drag to organize) |
| **Practice** | Review sessions run in a modal — practice everything, or a single topic/subtopic (space to reveal, 1–4 to rate) |
| **Cards** | Every flashcard and its schedule |
| **Search** | Live search across titles and note text |
| **Tutorials** | In-app help articles (seeded) |
| **Blog** | Study-technique articles; staff users author posts via `/admin/` |

### Editor cheatsheet

- `Enter` new bullet · `Tab` / `Shift+Tab` indent/outdent · `↑`/`↓` move · `Backspace` on empty bullet deletes
- `Front :: Back` → flashcard · `A ;; B` → bidirectional pair · `{{hidden}}` → cloze card
- `[[Document]]` → reference (auto-creates the document) · `#tag` → clickable tag
- `**bold**`, `*italic*`, `` `code` ``

## Accounts, subscriptions & administration

The service is **currently free** — every account gets the full product. Each account
carries a subscription type (**monthly**, **yearly**, or **lifetime**; new signups
default to monthly) that determines how it will be billed once payment integration
lands. Lifetime means full product access, never billed. The seeded `sethcstenzel`
account is lifetime + admin.

Accounts have a **role** (`user` or `admin`; superusers always count as admins).
Admins get a **🛡️ Admin** link in the sidebar to the in-app portal at `/manage/`,
where they can:

- search and edit accounts (email, subscription/billing plan, role),
- **ban / unban** users — a ban signs the user out, blocks sign-in
  (`is_active=False`), and bans their email from registering again,
- manage the banned-email list directly,
- **force a password change** — the user is routed to the password form on their
  next request and can't use the app until they set a new password.

Signup requires a unique, non-banned email. Users can change their own password
under Settings → Password.

## Push notifications (phones & desktops)

Built-in Web Push (VAPID) — works on desktop Chrome/Edge/Firefox, Android, and iOS
(16.4+, after the user adds the app to their home screen; the site ships a PWA manifest
and service worker for exactly that).

- Users enable notifications per device on **Settings → Push notifications**, and can
  send themselves a test notification.
- The **daily study reminder** ("You have N cards ready for review") is sent by:
  ```bash
  uv run manage.py send_due_reminders
  ```
  Schedule it once or twice daily via cron / Windows Task Scheduler. Only users who
  enabled the reminder toggle and registered a device are notified.
- VAPID keys are auto-generated on first use into `vapid_private_key.pem` (gitignored) —
  keep it with your backups, since subscriptions are bound to it. Set
  `EZMEMORY_VAPID_CLAIM` (default `mailto:admin@ezmemory.cloud`).
- Web Push requires HTTPS in production (localhost works for development). Devices are
  capped at 10 per account; dead subscriptions are pruned automatically.

## Security & abuse protection (operator notes)

**Password storage.** Passwords are hashed with **Argon2id** (OWASP's recommended
algorithm) via `argon2-cffi`; PBKDF2 and friends remain as verify-only fallbacks, and any
pre-Argon2 hash is transparently upgraded on the user's next successful login. Django's
password validators (length, common-password, similarity, numeric-only) are enforced at
signup. Passwords are never logged or stored in plaintext anywhere.

**Storage abuse.** The service is text-only by design — there are no file-upload
endpoints, no `MEDIA_ROOT`, no form accepts a file, and `FILE_UPLOAD_HANDLERS` is empty,
so PDFs, images, and video are rejected at the framework level. On top of that:

- Request bodies are capped at 256 KB (`DATA_UPLOAD_MAX_MEMORY_SIZE`).
- Per-account quotas (all tunable in `ezmemory/settings.py`): 10,000 bullets,
  1,000 documents, 100 topics, 2,000 characters per bullet, 200 per title.
  Worst case is roughly ~20–40 MB of text per account.
- Review history is pruned to the 10 most recent reviews per card.
- Signups are throttled to 5 accounts per source IP per hour.

Quota violations surface to users as inline error messages, not silent failures.

**Data safety.** `db.sqlite3` is live user data — treat it that way:

- `uv run manage.py backupdb` snapshots it to `backups/db-<timestamp>.sqlite3`
  (keeps the newest 30; schedule it daily alongside `send_due_reminders`).
- `manage.py flush` is guarded: it refuses to run unless `EZMEMORY_ALLOW_FLUSH=1`
  is set, so the database can't be wiped by a reflexive command.
- Set `EZMEMORY_DB_PATH` to point the app (and any test scripts) at a throwaway
  copy of the database instead of the real one.

**Deployment (ezmemory.cloud).** Runs on a Linux VPS with nginx,
gunicorn and systemd. Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`,
`DJANGO_ALLOWED_HOSTS=ezmemory.cloud`, and
`DJANGO_CSRF_TRUSTED_ORIGINS=https://ezmemory.cloud` in the environment. Run behind a
reverse proxy with TLS (required for Web Push); add proxy-level rate limiting for
defense in depth. All data lives in `db.sqlite3`, plus `vapid_private_key.pem` — back
both up.
