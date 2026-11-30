"""What an applicant may send with an application: skills, proof of work, files.

Shared by the Apply pop-up (through ``POST /api/jobs/<id>/apply/``) and any other
API client, so both always follow the same rules.
"""
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator

MAX_SKILLS = 10
MAX_SKILL_LENGTH = 30
MAX_LINKS = 5
MAX_LINK_LENGTH = 200
MAX_PROOF_NOTE = 1500
MAX_COVER_NOTE = 2000

CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}

_validate_url = URLValidator(schemes=["http", "https"])


def _split(value, pattern):
    """A list stays a list; a string is split on ``pattern``."""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(v) for v in value]
    return re.split(pattern, str(value))


def clean_skills(value):
    """-> (list of skills, error or None). 'Cooking, cleaning' and ['Cooking'] both work."""
    seen, skills = set(), []
    for raw in _split(value, r"[,;\n]"):
        skill = " ".join(raw.split())
        if skill and skill.lower() not in seen:
            seen.add(skill.lower())
            skills.append(skill)
    if not skills:
        return [], "Add at least one skill."
    if len(skills) > MAX_SKILLS:
        return skills, f"Add up to {MAX_SKILLS} skills."
    if any(len(s) > MAX_SKILL_LENGTH for s in skills):
        return skills, f"Keep each skill under {MAX_SKILL_LENGTH + 1} characters."
    return skills, None


def clean_links(value):
    """-> (list of https links, error or None). 'facebook.com/juan' gets 'https://' added."""
    seen, links = set(), []
    for raw in _split(value, r"\s+"):
        link = raw.strip()
        if not link:
            continue
        if not re.match(r"^[a-z][a-z0-9+.-]*://", link, re.I):
            link = "https://" + link
        if len(link) > MAX_LINK_LENGTH:
            return links, f"A link can be {MAX_LINK_LENGTH} characters at most."
        try:
            _validate_url(link)
        except ValidationError:
            return links, f"\u201c{raw[:40]}\u201d isn\u2019t a web link. Paste the full address."
        if link.lower() not in seen:
            seen.add(link.lower())
            links.append(link)
    if len(links) > MAX_LINKS:
        return links, f"Add up to {MAX_LINKS} links."
    return links, None


def _looks_like(upload, ext):
    """Check the first bytes match the extension, so a renamed file can't slip in."""
    head = upload.read(16)
    upload.seek(0)
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    return False


def clean_attachments(uploads):
    """-> (list of (file, content_type), error or None)."""
    uploads = list(uploads or [])
    if len(uploads) > settings.APPLICATION_ATTACHMENT_MAX_FILES:
        return [], f"Attach up to {settings.APPLICATION_ATTACHMENT_MAX_FILES} files."
    checked = []
    mb = settings.APPLICATION_ATTACHMENT_MAX_BYTES // (1024 * 1024)
    for upload in uploads:
        name = upload.name or "file"
        ext = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
        if ext not in settings.APPLICATION_ATTACHMENT_EXTENSIONS:
            return [], f"\u201c{name[:40]}\u201d isn\u2019t a photo or PDF (use .jpg, .png, .webp or .pdf)."
        if upload.size > settings.APPLICATION_ATTACHMENT_MAX_BYTES:
            return [], f"\u201c{name[:40]}\u201d is over {mb} MB."
        if upload.size == 0 or not _looks_like(upload, ext):
            return [], f"\u201c{name[:40]}\u201d can\u2019t be opened as {ext[1:].upper()}. Try another file."
        checked.append((upload, CONTENT_TYPES[ext]))
    return checked, None


def clean_application_input(data, uploads=()):
    """Validate everything an applicant sends.

    ``data`` holds cover_note, skills, work_proof_note, proof_links.
    Returns (cleaned, files, errors): ``errors`` maps a field name to a list of messages
    and is empty when everything is fine.
    """
    errors = {}

    cover_note = (data.get("cover_note") or "").strip()
    if len(cover_note) > MAX_COVER_NOTE:
        errors["cover_note"] = [f"Max {MAX_COVER_NOTE} characters."]

    skills, problem = clean_skills(data.get("skills"))
    if problem:
        errors["skills"] = [problem]

    proof_note = (data.get("work_proof_note") or "").strip()
    if len(proof_note) > MAX_PROOF_NOTE:
        errors["work_proof_note"] = [f"Max {MAX_PROOF_NOTE} characters."]

    links, problem = clean_links(data.get("proof_links"))
    if problem:
        errors["proof_links"] = [problem]

    files, problem = clean_attachments(uploads)
    if problem:
        errors["attachments"] = [problem]

    cleaned = {
        "cover_note": cover_note,
        "skills": ", ".join(skills),
        "work_proof_note": proof_note,
        "proof_links": links,
    }
    return cleaned, files, errors
