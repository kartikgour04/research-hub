# Research Intelligence and Collaboration Hub

A Django web platform where researchers store papers, work together in project teams, and get
data-driven insights: similar-paper suggestions, automatic keywords and trend charts.

Built from the *Full Project Report* (Nov 2026). Every "must build" and "should build" feature is
implemented, plus most of Module C.

| Module | Feature | Where |
|---|---|---|
| A · Core | Signup, login, logout, password reset/change, profile (institution, interests, bio, avatar) | `accounts/` |
| A · Core | Paper library: add/edit/delete, PDF upload (PDF-only, ≤ 10 MB, signature checked), DOI, link | `papers/` |
| A · Core | Tags (many-to-many) and folders; search + filters (title/author/abstract/keyword, year, tag, folder, source), sorting, pagination | `papers/` |
| A · Core | Projects with roles (owner / member / reviewer), invite by username or email, change role, remove, leave | `projects/` |
| A · Core | Share library papers into a project; threaded comments with replies | `projects/` |
| A · Core | Task board: To do / Doing / Done, assignee, due date, drag-and-drop (buttons without JS) | `projects/` |
| B · Intelligence | Similar papers: TF-IDF on title + abstract, cosine similarity, top 5 on every paper page | `insights/services.py` |
| B · Intelligence | Keyword extraction on save, offered as one-click suggested tags | `insights/services.py` |
| B · Intelligence | Dashboard: papers per year, top 10 keywords, top authors, tasks by status (+ table views) | `insights/` |
| B · Intelligence | arXiv search, abstract preview, one-click import; CrossRef DOI lookup to pre-fill the form | `discovery/` |
| C · Extras | In-app notifications (added to project, task assigned, reply, paper shared) | `projects/` |
| C · Extras | Citation export: BibTeX and APA, per paper, per library filter, per project | `papers/citations.py` |
| C · Extras | Activity feed per project | `projects/` |
| C · Extras | Co-authorship network graph (vis.js) | `insights/` |
| C · Extras | Similarity check of pasted text or an uploaded PDF against your papers | `insights/` |
| Admin | Django admin for every model, disable/enable users, site-wide analytics for staff | `/admin/`, `/dashboard/?scope=site` |

Not built (optional in the report): live chat with Django Channels, a REST API.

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
| `admin` | Superuser for `/admin/` and site-wide analytics |

Run `python manage.py seed_demo --reset` to rebuild the demo data. The abstracts in the sample
data are short summaries written for the demo, not the papers' original abstracts.

For your own admin account: `python manage.py createsuperuser`.

## Viva demo script (section 10.5 of the report)

1. Sign up two users (or use `asha` and `ravi`).
2. As Asha, add papers: one by PDF upload, one with **Discover → Import**, one by **Fill from DOI**.
3. Show **Library** search and filters, then open a paper: similar papers, suggested tags, citation box.
4. **Projects → New project**, open **Members**, invite Ravi as *member*; share a paper from its page.
5. Open the paper inside the project, post a comment, log in as Ravi and reply. Add a task and drag it to *Done*.
6. Open the **Dashboard** and explain each chart (each has a *View as table* toggle).
7. Log in as `meera` and show that Asha's project returns 404.

## Project structure

```
research_hub/
  manage.py
  config/       settings (env-driven), urls, wsgi
  accounts/     Profile model, signup, profile pages, shared template filters (templatetags/ui.py)
  papers/       Paper, Tag, Folder; search, upload, PDF text extraction, citations
  projects/     Project, Membership, ProjectPaper, Comment, Task, Notification, Activity;
                access.py (membership checks), events.py (activity + notifications), seed_demo
  insights/     services.py (TF-IDF, keywords, analytics, co-author graph), dashboard views
  discovery/    arxiv.py, crossref.py clients, search + import views
  templates/    base.html and one folder per app
  static/       css/app.css, js/app.js
  media/        uploaded PDFs and avatars (git-ignored)
```

## How the intelligence layer works

- **Similar papers** — every paper the viewer can access (own library + papers shared into their
  projects) is turned into a TF-IDF vector of `title title abstract` (the title counts twice), with
  English + academic stop words removed and plurals folded. Cosine similarity against the current
  paper gives the ranking; the top 5 above 0.01 are shown. Results are cached until the library
  changes. Papers from other people's private libraries are never candidates.
- **Keywords** — when a paper is saved, its text is scored with TF-IDF (unigrams and bigrams)
  against the whole stored corpus, so words common to every paper score low. A two-word phrase only
  counts if it recurs across papers. The top 5 are stored in `Paper.keywords` and shown as suggested
  tags. Only terms that occur in the paper itself can score, so nothing leaks from other libraries.
- **PDF text** — if a PDF is uploaded without an abstract, `pdfplumber` reads the first pages to
  fill it in (scanned PDFs without a text layer are skipped).

Limitations (as in the report): TF-IDF matches words, not meaning; recommendations only cover
stored papers; comments appear after a page refresh.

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

57 tests cover every row of the report's testing plan: signup creates a profile, wrong password,
PDF upload, title search, a non-member getting 404, a reviewer blocked from deleting/sharing,
comment + reply, moving a task to Done, recommendations with one paper, and arXiv with no internet
(mocked) — plus folders, citations, CrossRef, notifications and redirect safety.

## Deployment (Render or Railway)

1. Push to GitHub.
2. Create a PostgreSQL database and a web service from the repo.
3. Environment variables: `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS=your-app.onrender.com`,
   `CSRF_TRUSTED_ORIGINS=https://your-app.onrender.com`, `DATABASE_URL` (from the database).
4. Build command: `./build.sh` (installs, collects static files, migrates).
   Start command: `gunicorn config.wsgi`. Railway/Heroku-style hosts can use the `Procfile`.
5. Open the live link and test signup, upload and a project.

Free tiers usually have temporary disks, so uploaded PDFs can vanish on restart; that is fine for a
demo, but use cloud file storage for real use.

## Troubleshooting

- **arXiv/CrossRef say "a secure connection could not be made"** — a company proxy or antivirus is
  inspecting HTTPS. Set `REQUESTS_CA_BUNDLE` in `.env` to that proxy's CA certificate file.
- **Password-reset email** — in development it is printed in the `runserver` console.
