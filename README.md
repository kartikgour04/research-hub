# Research Intelligence and Collaboration Hub

A simple Django web platform where researchers keep their papers, share them with a project team,
discuss them, and track tasks together.

| Feature | Where |
|---|---|
| Signup with email confirmation link, login, logout, password reset by email, profile | `accounts/` |
| Home page: your stats, your open tasks, recent papers, project activity | `accounts/` |
| One search box (top bar) for your papers, papers shared with you, projects and tasks | `accounts/` |
| Paper library: add/edit/delete, PDF upload (PDF-only, ≤ 10 MB, signature checked), link, tags | `papers/` |
| Library search (every word must match title, authors, abstract or a tag), tag filter, sorting | `papers/` |
| Projects with roles (owner / member / reviewer), invite by username or email, change role, remove, leave | `projects/` |
| Share library papers into a project; threaded discussion with replies | `projects/` |
| Task board: To do / Doing / Done, quick-add bar, assignee, due date, drag-and-drop | `projects/` |
| In-app notifications and a per-project activity feed | `projects/` |
| Find papers on arXiv and add them to your library in one click | `discovery/` |
| Django admin for every model | `/admin/` |

## Quick start

Requires Python 3.10+ (tested on 3.14).

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # optional for local use
python manage.py migrate
python manage.py seed_demo        # optional: sample users, papers, projects
python manage.py runserver
```

Open http://127.0.0.1:8000.

### Demo accounts

`python manage.py seed_demo` creates four users that all share the password defined as
`DEMO_PASSWORD` in `projects/management/commands/seed_demo.py`:

| User | Role in the demo |
|---|---|
| `asha` | Owns *Transformer Literature Review*, reviewer in *Graph Learning Survey*, 12 papers |
| `ravi` | Member of Asha's project, owns *Graph Learning Survey*, 8 papers |
| `meera` | Owns a private project neither Asha nor Ravi can see (the access-control demo) |
| `admin` | Superuser for `/admin/` |

Run `python manage.py seed_demo --reset` to rebuild the demo data. The abstracts in the sample
data are short summaries written for the demo, not the papers' original abstracts.

For your own admin account: `python manage.py createsuperuser`.

## Demo walkthrough

1. Sign up two users (or use `asha` and `ravi`).
2. As Asha, add papers: one by PDF upload and one with **Find on arXiv → Add to library**.
3. Use the top search bar and the **My Library** search and tag chips, then open a paper.
4. **New project**, open **Team**, invite Ravi as *member*; share a paper from its page.
5. Open the paper inside the project, post a comment, log in as Ravi and reply.
6. On **Tasks**, type a task in the quick-add bar, press Enter, then drag it to *Done*.
7. Log in as `meera` and show that Asha's project returns 404.

## Project structure

```
research_hub/
  manage.py
  config/       settings (env-driven), urls, wsgi
  accounts/     Profile model, signup, profile pages, home dashboard, site-wide search,
                shared template filters (templatetags/ui.py)
  papers/       Paper, Tag; search, upload, PDF text extraction
  projects/     Project, Membership, ProjectPaper, Comment, Task, Notification, Activity;
                access.py (membership checks), events.py (activity + notifications), seed_demo
  discovery/    arxiv.py client, search + import views
  templates/    base.html and one folder per app
  static/       css/app.css, js/app.js
  media/        uploaded PDFs and avatars (git-ignored)
```

## Email (signup confirmation and password reset)

New accounts get an email with a confirmation link and cannot log in until they click it
(the link works for 24 hours; the "Check your inbox" page can resend it). Password reset also
sends a real email.

Without SMTP settings, emails are printed in the `runserver` console. To send real emails with
Gmail:

1. Turn on 2-Step Verification for your Google account.
2. Create an App Password at https://myaccount.google.com/apppasswords.
3. Put these lines in `.env` (copy `.env.example` first) and restart the server:

```
EMAIL_HOST_USER=you@gmail.com
EMAIL_HOST_PASSWORD=your-16-letter-app-password
```

Other providers work too: set `EMAIL_HOST`, `EMAIL_PORT` and `EMAIL_USE_TLS`.
Set `REQUIRE_EMAIL_VERIFICATION=False` to let people log in without confirming.

## PDF text

If a PDF is uploaded without an abstract, `pdfplumber` reads the first pages to fill it in
(scanned PDFs without a text layer are skipped).

## Security

- Every project view goes through `projects.access.get_membership`, so non-members get a 404.
- Reviewers can read and comment but not share papers or change tasks (`require_editor`); only owners
  invite, remove and change roles (`require_owner`).
- Paper edits and deletes filter by `uploaded_by=request.user`; PDFs are served through a view that
  checks access, under random file names.
- Uploads: `.pdf` only, `%PDF` signature checked, size limit `MAX_UPLOAD_MB` (default 10).
- CSRF tokens on every form, logout by POST, redirects validated with `url_has_allowed_host_and_scheme`.
- `SECRET_KEY`, `DEBUG`, `DATABASE_URL` come from the environment / `.env` (git-ignored). With
  `DEBUG=False`, HTTPS redirects and secure cookies switch on.

## Tests

```bash
python manage.py test
```

The tests cover signup, wrong password, PDF upload, library and site-wide search, a non-member
getting 404, a reviewer blocked from deleting/sharing, comment + reply, adding a task with only a
title, moving a task to Done, arXiv with no internet (mocked), notifications and redirect safety.

## Deployment (Render)

The repository includes `render.yaml`, a Render Blueprint that creates the website, a free
PostgreSQL database and a random `SECRET_KEY` in one step.

1. Sign in at https://render.com with GitHub.
2. **New > Blueprint**, pick this repository, and confirm.
3. When asked, enter `EMAIL_HOST_USER` (your Gmail address) and `EMAIL_HOST_PASSWORD`
   (a Gmail App Password) so signup confirmation and password-reset emails can be sent.
4. Wait for the first build (it installs packages, collects static files and runs migrations),
   then open the `https://<name>.onrender.com` link and sign up.

Optional: open the service's **Shell** tab and run `python manage.py createsuperuser` for
`/admin/`, or `python manage.py seed_demo` for sample data.

Railway or Heroku-style hosts can use the `Procfile` instead, with the environment variables
from `.env.example`.

Free tiers usually have temporary disks, so uploaded PDFs can vanish on restart; that is fine for a
demo, but use cloud file storage for real use.

## Troubleshooting

- **arXiv says "a secure connection could not be made"** — a company proxy or antivirus is
  inspecting HTTPS. Set `REQUESTS_CA_BUNDLE` in `.env` to that proxy's CA certificate file.
- **Emails not arriving** — check the spam folder; make sure `EMAIL_HOST_PASSWORD` is a Gmail
  *App Password*, not your normal password. Errors are logged in the `runserver` console.
