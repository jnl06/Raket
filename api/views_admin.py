"""Actions for the admin panel. Only the one administrator account may call these."""
from django.contrib.auth import get_user_model
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone

from accounts.models import Profile, is_site_admin
from jobs.models import Job

from .utils import ApiError, api_view, json_body, require_auth

User = get_user_model()


def require_admin(request):
    user = require_auth(request)
    if not is_site_admin(user):
        raise ApiError(403, "admin_only", "Only the Raket admin can do this.")
    return user


@api_view("PATCH")
def admin_user(request, user_id):
    """Deactivate or reactivate a person: {"is_active": false}. They can't sign in while deactivated."""
    admin = require_admin(request)
    target = get_object_or_404(User.objects.select_related("profile"), pk=user_id)
    profile = getattr(target, "profile", None)
    if target.pk == admin.pk or (profile and profile.role == Profile.Role.ADMIN):
        raise ApiError(403, "admin_protected", "The admin account can't be deactivated.")

    value = json_body(request).get("is_active")
    if not isinstance(value, bool):
        raise ApiError(
            400, "validation_error", "Send is_active as true or false.", {"is_active": ["Use true or false."]}
        )
    if target.is_active != value:
        target.is_active = value
        target.save(update_fields=["is_active"])
    return JsonResponse({"user": {"id": target.pk, "is_active": target.is_active}})


@api_view("PATCH", "DELETE")
def admin_job(request, job_id):
    """PATCH {"status": "active" | "closed"} to close or reopen a post; DELETE to remove it."""
    require_admin(request)
    job = get_object_or_404(Job, pk=job_id)

    if request.method == "DELETE":
        job.delete()  # its applications (and their files) go with it
        return JsonResponse({"ok": True})

    status = json_body(request).get("status")
    if status not in Job.Status.values:
        raise ApiError(
            400, "validation_error", "Invalid status.", {"status": ["Choose active or closed."]}
        )
    if status == Job.Status.ACTIVE and job.work_date < timezone.localdate():
        raise ApiError(409, "work_date_passed", "The work date has passed, so this job can't be reopened.")
    if job.status != status:
        job.status = status
        job.save(update_fields=["status", "updated_at"])
    return JsonResponse({"job": {"id": job.pk, "status": job.status}})
