"""The admin panel: overview, people, jobs and applications.

Only the one administrator account can open these pages (see ``admin_only``). Lists are
rendered on the server; the actions (deactivate a person, close or delete a job) call
the JSON API in ``api/views_admin.py`` from ``static/js/adminpanel.js``.
"""
from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from accounts.models import Profile, is_site_admin
from jobs.models import Application, Job
from jobs.queries import clean_choice, jobs_with_poster

User = get_user_model()
PER_PAGE = 15

# Order and colours of the application pipeline bar on the overview.
PIPELINE = (
    (Application.Status.SUBMITTED, "Waiting for the household"),
    (Application.Status.UNDER_REVIEW, "Being reviewed"),
    (Application.Status.HIRED, "Hired"),
    (Application.Status.REJECTED, "Not selected"),
)


def admin_only(view):
    """Signed-out visitors go to sign in. Everyone else who isn't the admin gets a 404,
    so the panel's existence isn't advertised."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), "accounts:signin")
        if not is_site_admin(request.user):
            return render(request, "404.html", status=404)
        return view(request, *args, **kwargs)

    return wrapper


def _tabs(request, options, current, counts, params):
    """[{value, label, count, active, query}]; each link keeps the search text."""
    tabs = []
    for value, label in options:
        query = {**params, **({"tab": value} if value else {})}
        tabs.append(
            {
                "value": value,
                "label": label,
                "count": counts.get(value or "all", 0),
                "active": value == current,
                "query": urlencode({k: v for k, v in query.items() if v}),
            }
        )
    return tabs


def _page(request, qs):
    return Paginator(qs, PER_PAGE).get_page(request.GET.get("page"))


def _page_query(**params):
    return urlencode({k: v for k, v in params.items() if v})


@admin_only
def overview(request):
    now = timezone.now()
    week_ago = now - timedelta(days=7)

    people = User.objects.exclude(profile__role=Profile.Role.ADMIN)
    by_role = people.aggregate(
        seekers=Count("id", filter=Q(profile__role=Profile.Role.SEEKER)),
        providers=Count("id", filter=Q(profile__role=Profile.Role.PROVIDER)),
        new_this_week=Count("id", filter=Q(date_joined__gte=week_ago)),
    )

    job_totals = Job.objects.aggregate(
        total=Count("id"),
        open_now=Count("id", filter=Q(status=Job.Status.ACTIVE, work_date__gte=timezone.localdate())),
        closed=Count("id", filter=Q(status=Job.Status.CLOSED)),
    )

    status_counts = Application.objects.aggregate(
        total=Count("id"),
        this_week=Count("id", filter=Q(created_at__gte=week_ago)),
        **{s.value: Count("id", filter=Q(status=s.value)) for s in Application.Status},
    )
    total = status_counts["total"]
    pipeline = [
        {
            "value": status.value,
            "label": label,
            "count": status_counts[status.value],
            "percent": round(status_counts[status.value] * 100 / total, 1) if total else 0,
        }
        for status, label in PIPELINE
    ]

    waiting = list(
        Application.objects.filter(status=Application.Status.SUBMITTED)
        .select_related("job", "applicant__profile")
        .order_by("created_at")[:6]
    )
    for app in waiting:
        app.days_waiting = (now - app.created_at).days

    newest_people = (
        people.select_related("profile").order_by("-date_joined", "-id")[:6]
    )

    return render(
        request,
        "adminpanel/overview.html",
        {
            "section": "overview",
            "by_role": by_role,
            "jobs": job_totals,
            "apps": status_counts,
            "pipeline": pipeline,
            "waiting": waiting,
            "newest_people": newest_people,
        },
    )


@admin_only
def people(request):
    q = request.GET.get("q", "").strip()
    tab = request.GET.get("tab", "")
    if tab not in ("job_seeker", "job_provider", "deactivated"):
        tab = ""

    base = User.objects.select_related("profile")
    if q:
        base = base.filter(
            Q(profile__full_name__icontains=q)
            | Q(email__icontains=q)
            | Q(profile__phone__icontains=q)
        )
    counts = base.aggregate(
        all=Count("id"),
        job_seeker=Count("id", filter=Q(profile__role=Profile.Role.SEEKER)),
        job_provider=Count("id", filter=Q(profile__role=Profile.Role.PROVIDER)),
        deactivated=Count("id", filter=Q(is_active=False)),
    )
    if tab == "deactivated":
        qs = base.filter(is_active=False)
    elif tab:
        qs = base.filter(profile__role=tab)
    else:
        qs = base
    qs = qs.annotate(
        jobs_posted=Count("posted_jobs", distinct=True),
        applications_sent=Count("applications", distinct=True),
    ).order_by("-date_joined", "-id")

    page = _page(request, qs)
    for person in page.object_list:
        profile = getattr(person, "profile", None)
        person.display = (profile.full_name if profile else "") or person.get_username()
        person.role_label = profile.get_role_display() if profile else "No profile"
        person.is_admin = bool(profile and profile.role == Profile.Role.ADMIN)

    return render(
        request,
        "adminpanel/people.html",
        {
            "section": "people",
            "page": page,
            "people": page.object_list,
            "q": q,
            "tab": tab,
            "tabs": _tabs(
                request,
                (
                    ("", "Everyone"),
                    ("job_seeker", "Job seekers"),
                    ("job_provider", "Job providers"),
                    ("deactivated", "Deactivated"),
                ),
                tab,
                counts,
                {"q": q},
            ),
            "page_query": _page_query(q=q, tab=tab),
        },
    )


@admin_only
def jobs(request):
    q = request.GET.get("q", "").strip()
    tab = clean_choice(request.GET.get("tab"), Job.Status.choices) or ""

    base = jobs_with_poster()
    if q:
        base = base.filter(
            Q(title__icontains=q)
            | Q(location__icontains=q)
            | Q(posted_by__profile__full_name__icontains=q)
        )
    counts = {
        "all": base.count(),
        Job.Status.ACTIVE: base.filter(status=Job.Status.ACTIVE).count(),
        Job.Status.CLOSED: base.filter(status=Job.Status.CLOSED).count(),
    }
    qs = base.filter(status=tab) if tab else base
    page = _page(request, qs.order_by("-created_at", "-id"))
    today = timezone.localdate()
    for job in page.object_list:
        job.work_date_passed = job.work_date < today

    return render(
        request,
        "adminpanel/jobs.html",
        {
            "section": "jobs",
            "page": page,
            "jobs": page.object_list,
            "q": q,
            "tab": tab,
            "tabs": _tabs(
                request,
                (("", "All jobs"), ("active", "Active"), ("closed", "Closed")),
                tab,
                counts,
                {"q": q},
            ),
            "page_query": _page_query(q=q, tab=tab),
        },
    )


@admin_only
def applications(request):
    q = request.GET.get("q", "").strip()
    tab = clean_choice(request.GET.get("tab"), Application.Status.choices) or ""

    base = Application.objects.all()
    if q:
        base = base.filter(
            Q(applicant__profile__full_name__icontains=q)
            | Q(applicant__email__icontains=q)
            | Q(job__title__icontains=q)
            | Q(skills__icontains=q)
        )
    counts = base.aggregate(
        all=Count("id"),
        **{s.value: Count("id", filter=Q(status=s.value)) for s in Application.Status},
    )
    qs = base.filter(status=tab) if tab else base
    qs = (
        qs.select_related("job", "applicant__profile")
        .prefetch_related("attachments")
        .order_by("-created_at", "-id")
    )
    page = _page(request, qs)
    for app in page.object_list:
        profile = getattr(app.applicant, "profile", None)
        app.applicant_name = (profile.full_name if profile else "") or app.applicant.get_username()
        app.skills_shown = app.skill_list[:3]
        app.skills_more = max(len(app.skill_list) - 3, 0)
        app.file_count = len(app.attachments.all())
        app.link_count = len(app.proof_links or [])

    return render(
        request,
        "adminpanel/applications.html",
        {
            "section": "applications",
            "page": page,
            "applications": page.object_list,
            "q": q,
            "tab": tab,
            "tabs": _tabs(
                request,
                (("", "All"), *[(s.value, s.label) for s in Application.Status]),
                tab,
                counts,
                {"q": q},
            ),
            "page_query": _page_query(q=q, tab=tab),
        },
    )


@admin_only
def application_detail(request, pk):
    app = get_object_or_404(
        Application.objects.select_related("job", "job__posted_by__profile", "applicant__profile")
        .prefetch_related("attachments"),
        pk=pk,
    )
    profile = getattr(app.applicant, "profile", None)
    return render(
        request,
        "adminpanel/application_detail.html",
        {
            "section": "applications",
            "app": app,
            "profile": profile,
            "applicant_name": (profile.full_name if profile else "") or app.applicant.get_username(),
            "attachments": list(app.attachments.all()),
        },
    )
