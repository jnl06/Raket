"""Apply with skills and proof of work (links, a note, photos/PDF) and who may open the files."""
import json
import shutil
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from jobs.models import Application, ApplicationAttachment, Job

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"
TMP_MEDIA = tempfile.mkdtemp()
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
PDF = b"%PDF-1.4\n" + b"0" * 64


def make_user(email, role, name):
    user = User.objects.create_user(username=email, email=email, password=PASSWORD)
    Profile.objects.create(user=user, role=role, full_name=name, phone="09171234567")
    return user


def png(name="work.png", data=PNG):
    return SimpleUploadedFile(name, data, content_type="image/png")


@override_settings(MEDIA_ROOT=TMP_MEDIA, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ApplyWithProofTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.provider = make_user("reyes@example.com", Profile.Role.PROVIDER, "Reyes")
        self.seeker = make_user("ana@example.com", Profile.Role.SEEKER, "Ana Cruz")
        self.other = make_user("ben@example.com", Profile.Role.SEEKER, "Ben Lim")
        self.job = Job.objects.create(
            posted_by=self.provider, title="House Cleaning", category="house_cleaning",
            description="Clean.", location="Lucena", work_date=date.today() + timedelta(days=3),
            work_schedule="morning", employment_type="one_time", duration="one_day",
            estimated_payment=500, pay_period="day", number_of_workers=1,
        )
        self.url = reverse("api:job_apply", kwargs={"job_id": self.job.pk})

    def client_for(self, user=None):
        c = Client()
        if user:
            c.force_login(user)
        return c

    def apply(self, data=None, files=(), user=None):
        body = {"skills": "Mopping, Deep cleaning", **(data or {})}
        if files:
            body["attachments"] = list(files)
        return self.client_for(user or self.seeker).post(self.url, body)  # multipart

    # ---- sending ----
    def test_multipart_apply_saves_skills_proof_links_and_files(self):
        r = self.client_for(self.seeker).post(
            self.url,
            {
                "skills": "Mopping, deep cleaning,  mopping ",
                "work_proof_note": "Cleaned 3 homes.",
                "cover_note": "Hello!",
                "proof_links": ["facebook.com/ana.cleans", "https://example.com/photos"],
                "attachments": [png(), SimpleUploadedFile("ref.pdf", PDF, content_type="application/pdf")],
            },
        )
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()["application"]
        self.assertEqual(body["skills"], ["Mopping", "deep cleaning"])  # duplicate dropped
        self.assertEqual(body["proof_links"], ["https://facebook.com/ana.cleans", "https://example.com/photos"])
        self.assertEqual(body["work_proof_note"], "Cleaned 3 homes.")
        self.assertEqual([a["name"] for a in body["attachments"]], ["work.png", "ref.pdf"])
        self.assertEqual([a["is_image"] for a in body["attachments"]], [True, False])
        app = Application.objects.get()
        self.assertEqual(app.attachments.count(), 2)
        self.assertTrue(Path(app.attachments.first().file.path).exists())

    def test_json_apply_with_lists_works_without_files(self):
        r = self.client_for(self.seeker).post(
            self.url, json.dumps({"skills": ["Cooking"], "proof_links": ["example.com/a"]}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["application"]["skills"], ["Cooking"])

    def test_skills_are_required(self):
        r = self.apply({"skills": " , "})
        self.assertEqual(r.status_code, 400)
        self.assertIn("skills", r.json()["error"]["fields"])
        self.assertEqual(Application.objects.count(), 0)

    def test_skill_limits(self):
        self.assertIn("skills", self.apply({"skills": ", ".join(f"skill{i}" for i in range(11))}).json()["error"]["fields"])
        self.assertIn("skills", self.apply({"skills": "x" * 31}).json()["error"]["fields"])

    def test_bad_links_and_too_many_links(self):
        r = self.apply({"proof_links": ["not a link at all"]})
        self.assertIn("proof_links", r.json()["error"]["fields"])
        r = self.apply({"proof_links": [f"example.com/{i}" for i in range(6)]})
        self.assertIn("proof_links", r.json()["error"]["fields"])

    def test_file_rules(self):
        fields = lambda r: r.json()["error"]["fields"]  # noqa: E731
        self.assertIn("attachments", fields(self.apply(files=[SimpleUploadedFile("run.exe", b"MZ" + b"0" * 20)])))
        # a text file renamed to .png is not an image
        self.assertIn("attachments", fields(self.apply(files=[png("fake.png", b"just some text here...")])))
        self.assertIn("attachments", fields(self.apply(files=[png(f"{i}.png") for i in range(6)])))
        with override_settings(APPLICATION_ATTACHMENT_MAX_BYTES=50):
            self.assertIn("attachments", fields(self.apply(files=[png("big.png")])))
        self.assertEqual(Application.objects.count(), 0)
        self.assertEqual(ApplicationAttachment.objects.count(), 0)

    def test_state_rules_still_apply(self):
        self.assertEqual(self.apply(user=self.seeker).status_code, 201)
        self.assertEqual(self.apply(user=self.seeker).status_code, 409)
        self.assertEqual(self.client_for().post(self.url, {"skills": "x"}).status_code, 401)
        self.assertEqual(self.apply(user=self.provider).status_code, 403)

    # ---- opening the files ----
    def file_url(self, app, att):
        return reverse("api:application_attachment", kwargs={"application_id": app.pk, "attachment_id": att.pk})

    def test_who_can_open_an_attachment(self):
        self.assertEqual(self.apply(files=[png()]).status_code, 201)
        app = Application.objects.get()
        att = app.attachments.get()
        url = self.file_url(app, att)

        r = self.client_for(self.seeker).get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertEqual(b"".join(r.streaming_content), PNG)
        self.assertEqual(self.client_for(self.provider).get(url).status_code, 200)
        self.assertEqual(self.client_for(self.other).get(url).status_code, 403)
        self.assertEqual(self.client_for().get(url).status_code, 401)

    def test_withdrawing_deletes_the_files(self):
        self.apply(files=[png()])
        app = Application.objects.get()
        path = Path(app.attachments.get().file.path)
        self.assertTrue(path.exists())
        r = self.client_for(self.seeker).delete(reverse("api:application_detail", kwargs={"application_id": app.pk}))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(path.exists())

    def test_owner_list_includes_proof(self):
        self.apply({"work_proof_note": "Note"}, files=[png()])
        r = self.client_for(self.provider).get(reverse("api:job_applicants", kwargs={"job_id": self.job.pk}))
        item = r.json()["results"][0]
        self.assertEqual(item["skills"], ["Mopping", "Deep cleaning"])
        self.assertEqual(len(item["attachments"]), 1)
        # contact details are still held back until hired
        self.assertIsNone(item["applicant"]["phone"])

    def test_apply_pop_up_is_on_the_job_page(self):
        r = self.client_for(self.seeker).get(reverse("jobs:job_detail", args=[self.job.pk]))
        self.assertContains(r, "data-apply-dialog")
        self.assertContains(r, 'name="work_proof_note"')
        self.assertContains(r, "Sweeping and mopping")  # skill idea for house cleaning
