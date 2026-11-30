# Raket

A job listing web app built with Django.

## Setup

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py create_admin     # the one admin account (see below)
python manage.py runserver
```

## Project layout

```
Raket/                 repo root
├── manage.py
├── requirements.txt
├── Raket/             project package (settings, root urls, wsgi/asgi)
├── jobs/              jobs app (models, shared queries, pages, admin, tests)
│   └── templates/jobs/
├── accounts/          profiles + sign in / sign up / password reset pages, create_admin command
├── adminpanel/        admin panel pages at /admin-panel/ (the admin account only)
├── api/               JSON API under /api/ (see API.md)
├── templates/         project-wide templates (base.html)
└── static/            project-wide static files
```


## Admin account

Raket has exactly one admin. Create it once:

```bash
python manage.py create_admin --email you@example.com --name "Your Name"
```

Sign in at `/signin/` with that email and you land on the admin panel (`/admin-panel/`):
overview, people (deactivate / reactivate), jobs (close, reopen, delete) and applications
(skills and proof of work). The database allows only one admin, nobody can sign up as one,
and every other account gets a 404 on the panel. Use `create_admin`, not `createsuperuser`.

## Applying with skills and proof of work

On a job page, **Apply now** opens a pop-up. Job seekers add their skills (required), and
optionally a note about past work, links, and up to 5 photos or PDFs (5 MB each). Households
see it on **Manage applicants**; the admin sees it in the panel. Files are saved in `media/`
and only the applicant, the household that posted the job, and the admin can open them.

## Tests

```bash
python manage.py test
```

## Environment (optional)

`DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (`0` in production), `DJANGO_ALLOWED_HOSTS`, `RAKET_FRONTEND_URL` (used in password-reset emails).
