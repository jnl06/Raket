# Raket

A job listing web app for household work in the Philippines, built with Django. Households
(job providers) post jobs; workers (job seekers) browse, apply with their skills and proof of
work, and track their applications. One or more admins oversee the site.

Live site: https://raket-ecna.onrender.com

## Features

- **Job seekers:** browse and filter jobs, apply with skills, a note, links and photos/PDFs,
  track applications, and keep a profile with a resume.
- **Job providers (households):** post jobs, manage posted jobs, review applicants, hire or
  reject, close or repost.
- **Admins:** a panel for people, jobs and applications.
- **JSON API** under `/api/` for the same screens (see [API.md](API.md)).

Job categories: house cleaning, babysitter, cook/kitchen helper, laundry, gardening,
driver/delivery, errands, repairs/handyman, other. Pay is in pesos (per day, hour or whole job).

## Requirements

- Python 3.12 or newer (the project is developed on 3.14)
- Django 6.1 (installed from `requirements.txt`)
- SQLite (built in, no setup)

## Setup

```bash
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux
pip install -r requirements.txt
python manage.py migrate
python manage.py create_admin     # make an admin account (see below)
python manage.py runserver
```

Open http://127.0.0.1:8000/.

## Pages

| Path | Who | What |
|---|---|---|
| `/` | anyone | Home with popular categories |
| `/jobs/`, `/jobs/<id>/` | anyone | Search, filter, sort and view jobs |
| `/signup/`, `/signin/` | anyone | Create an account (worker or household) and sign in |
| `/forgot-password/`, `/reset-password/` | anyone | Password reset by email |
| `/post-job/` | household | Post a job |
| `/my-jobs/` | household | Manage posted jobs |
| `/applicants/` | household | Manage applicants (hire, reject, view proof of work) |
| `/my-applications/` | worker | Applied jobs and their status |
| `/admin-panel/` | admin | Overview, people, jobs, applications |

## Project layout

```
Raket/                 repo root
├── manage.py
├── requirements.txt
├── API.md             API reference
├── Raket/             project package (settings, root urls, wsgi/asgi)
├── jobs/              jobs app (models, shared queries, pages, tests)
│   └── templates/jobs/
├── accounts/          profiles, sign in / sign up / password reset pages, create_admin command
├── adminpanel/        admin panel pages at /admin-panel/ (admin accounts only)
├── api/               JSON API under /api/ (see API.md)
├── templates/         project-wide templates (base.html, includes/)
├── static/            project-wide CSS, JS and images
└── media/             uploaded resumes and proof of work (created at runtime, not in git)
```

## Admin account

Raket can have many admins. Create each one with:

```bash
python manage.py create_admin --email you@example.com --name "Your Name"
```

Leave out `--email` and the command asks for it. Sign in at `/signin/` with that email and you
land on the admin panel (`/admin-panel/`): overview, people (deactivate / reactivate), jobs
(close, reopen, delete) and applications (skills and proof of work). Nobody can sign up as an
admin, and every other account gets a 404 on the panel. Use `create_admin`, not
`createsuperuser`.

## Applying with skills and proof of work

On a job page, **Apply now** opens a pop-up. Job seekers add their skills (required), and
optionally a note about past work, links, and up to 5 photos or PDFs (5 MB each). Households
see it on **Manage applicants**; the admin sees it in the panel. Files are saved in `media/`
and only the applicant, the household that posted the job, and the admin can open them.

## API

JSON API with session auth and CSRF tokens, covering sign up and sign in, profile and resume,
jobs, applying, hiring, and admin actions. Full details are in [API.md](API.md).

## Tests

```bash
python manage.py test
```

Tests live in `api/`, `jobs/` and `adminpanel/`.