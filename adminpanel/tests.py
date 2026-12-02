import shutil
import tempfile
from datetime import date, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Profile
from jobs.models import Application, ApplicationAttachment, Job

User = get_user_model()
PASSWORD = "S3cure-pass-phrase!"
TMP_MEDIA = tempfile.mkdtemp()
FAST = dict(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])


def make_user(email, role, name):
    user = User.objects.create_user(username=email, email=email, password=PASSWORD)
    Profile.objects.create(user=user, role=role, full_name=name, phone="09171234567")
    return user


@override_settings(MEDIA_ROOT=TMP_MEDIA, **FAST)
class AdminTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.admin = make_user("admin@example.com", Profile.Role.ADMIN, "Raket Admin")
        self.provider = make_user("reyes@example.com", Profile.Role.PROVIDER, "Reyes")
        self.seeker = make_user("ana@example.com", Profile.Role.SEEKER, "Ana Cruz")
        self.job = Job.objects.create(
            posted_by=self.provider, title="House Cleaning", category="house_cleaning",
            description="Clean.", location="Lucena", work_date=date.today() + timedelta(days=3),
            work_schedule="morning", employment_type="one_time", duration="one_day",
            estimated_payment=500, pay_period="day", number_of_workers=1,
        )
        self.app = Application.objects.create(
            job=self.job, applicant=self.seeker, skills="Mopping, Deep cleaning",
            work_proof_note="Cleaned 3 homes.", proof_links=["https://example.com/a"],
        )
        ApplicationAttachment.objects.create(
            application=self.app, file=SimpleUploadedFile("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 20),
            original_name="a.png", content_type="image/png", size=28,
        )

    def login(self, user):
        c = Client()
        c.force_login(user)
        return c


class MultipleAdminTests(AdminTestCase):
    def test_database_allows_more_than_one_admin(self):
        other = User.objects.create_user(username="x@example.com", email="x@example.com", password=PASSWORD)
        Profile.objects.create(user=other, role=Profile.Role.ADMIN, full_name="Second")
        self.assertEqual(Profile.objects.filter(role=Profile.Role.ADMIN).count(), 2)

    def test_create_admin_command_adds_a_second_admin(self):
        import os
        os.environ["RAKET_ADMIN_PASSWORD"] = PASSWORD
        try:
            call_command("create_admin", email="second@example.com", stdout=StringIO())
        finally:
            del os.environ["RAKET_ADMIN_PASSWORD"]
        self.assertEqual(Profile.objects.filter(role=Profile.Role.ADMIN).count(), 2)

    def test_create_admin_command_makes_the_admin(self):
        Profile.objects.filter(role=Profile.Role.ADMIN).delete()
        with override_settings(), self.settings():
            import os
            os.environ["RAKET_ADMIN_PASSWORD"] = PASSWORD
            try:
                call_command("create_admin", email="Boss@Example.com", name="The Boss", stdout=StringIO())
            finally:
                del os.environ["RAKET_ADMIN_PASSWORD"]
        user = User.objects.get(email="boss@example.com")
        self.assertTrue(user.is_staff and user.is_superuser)
        self.assertEqual(user.profile.role, Profile.Role.ADMIN)

    def test_nobody_can_sign_up_as_admin(self):
        r = Client().post(
            reverse("api:register"),
            {"role": "admin", "full_name": "Sneaky", "email": "s@example.com", "phone": "09171234567",
             "password": PASSWORD, "confirm_password": PASSWORD, "agree_terms": True},
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("role", r.json()["error"]["fields"])
        self.assertEqual(Profile.objects.filter(role=Profile.Role.ADMIN).count(), 1)

    def test_signin_page_sends_the_admin_to_the_panel(self):
        r = self.login(self.admin).get(reverse("accounts:signin"))
        self.assertRedirects(r, reverse("adminpanel:overview"), fetch_redirect_response=False)
        self.assertRedirects(self.login(self.seeker).get(reverse("accounts:signin")), reverse("jobs:home"),
                             fetch_redirect_response=False)

    def test_login_api_returns_the_admin_role(self):
        r = Client().post(reverse("api:login"), {"email": "admin@example.com", "password": PASSWORD},
                          content_type="application/json")
        self.assertEqual(r.json()["user"]["role"], "admin")


class PanelAccessTests(AdminTestCase):
    def urls(self):
        return [
            reverse("adminpanel:overview"), reverse("adminpanel:people"), reverse("adminpanel:jobs"),
            reverse("adminpanel:applications"), reverse("adminpanel:application_detail", args=[self.app.pk]),
        ]

    def test_signed_out_goes_to_sign_in(self):
        for url in self.urls():
            r = Client().get(url)
            self.assertEqual(r.status_code, 302)
            self.assertIn(reverse("accounts:signin"), r["Location"])

    def test_everyone_else_gets_a_404(self):
        for user in (self.seeker, self.provider):
            for url in self.urls():
                self.assertEqual(self.login(user).get(url).status_code, 404, url)

    def test_admin_sees_every_page(self):
        c = self.login(self.admin)
        for url in self.urls():
            self.assertEqual(c.get(url).status_code, 200, url)

    def test_overview_numbers(self):
        r = self.login(self.admin).get(reverse("adminpanel:overview"))
        self.assertEqual(r.context["by_role"]["seekers"], 1)
        self.assertEqual(r.context["by_role"]["providers"], 1)
        self.assertEqual(r.context["jobs"]["open_now"], 1)
        self.assertEqual(r.context["pipeline"][0]["count"], 1)
        self.assertContains(r, "1 application is waiting")

    def test_lists_search_and_filter(self):
        c = self.login(self.admin)
        people = c.get(reverse("adminpanel:people"), {"q": "ana"})
        self.assertEqual([p.pk for p in people.context["people"]], [self.seeker.pk])
        providers = c.get(reverse("adminpanel:people"), {"tab": "job_provider"})
        self.assertEqual([p.pk for p in providers.context["people"]], [self.provider.pk])
        self.assertEqual(len(c.get(reverse("adminpanel:jobs"), {"tab": "closed"}).context["jobs"]), 0)
        apps = c.get(reverse("adminpanel:applications"), {"q": "deep clean"})
        self.assertEqual(len(apps.context["applications"]), 1)
        self.assertContains(apps, "1 file")

    def test_application_detail_shows_the_proof(self):
        r = self.login(self.admin).get(reverse("adminpanel:application_detail", args=[self.app.pk]))
        self.assertContains(r, "Deep cleaning")
        self.assertContains(r, "Cleaned 3 homes.")
        self.assertContains(r, "https://example.com/a")
        self.assertContains(r, "a.png")

    def test_admin_can_open_attachments(self):
        att = self.app.attachments.get()
        url = reverse("api:application_attachment", kwargs={"application_id": self.app.pk, "attachment_id": att.pk})
        self.assertEqual(self.login(self.admin).get(url).status_code, 200)

    def test_navbar_shows_admin_link_and_hides_menus(self):
        r = self.login(self.admin).get(reverse("jobs:home"))
        self.assertContains(r, "Admin panel")
        self.assertNotContains(r, 'id="menu-households"')
        seeker_page = self.login(self.seeker).get(reverse("jobs:home"))
        self.assertNotContains(seeker_page, "Admin panel")
        self.assertContains(seeker_page, 'id="menu-households"')


class PanelActionTests(AdminTestCase):
    def patch(self, client, name, data, **kw):
        import json
        return client.patch(reverse(f"api:{name}", kwargs=kw), json.dumps(data), content_type="application/json")

    def test_only_the_admin_can_use_admin_endpoints(self):
        for user in (self.seeker, self.provider):
            c = self.login(user)
            self.assertEqual(self.patch(c, "admin_user", {"is_active": False}, user_id=self.seeker.pk).status_code, 403)
            self.assertEqual(self.patch(c, "admin_job", {"status": "closed"}, job_id=self.job.pk).status_code, 403)
            self.assertEqual(c.delete(reverse("api:admin_job", kwargs={"job_id": self.job.pk})).status_code, 403)
        self.assertEqual(self.patch(Client(), "admin_user", {"is_active": False}, user_id=self.seeker.pk).status_code, 401)
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, "active")

    def test_deactivate_and_reactivate_a_person(self):
        c = self.login(self.admin)
        self.assertEqual(self.patch(c, "admin_user", {"is_active": False}, user_id=self.seeker.pk).status_code, 200)
        self.seeker.refresh_from_db()
        self.assertFalse(self.seeker.is_active)

        # they can't sign in, and they're told why (only with the right password)
        login = lambda pw: Client().post(  # noqa: E731
            reverse("api:login"), {"email": "ana@example.com", "password": pw}, content_type="application/json")
        r = login(PASSWORD)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "account_deactivated"))
        self.assertEqual(login("wrong-password").json()["error"]["code"], "invalid_credentials")

        self.assertEqual(self.patch(c, "admin_user", {"is_active": True}, user_id=self.seeker.pk).status_code, 200)
        self.assertEqual(login(PASSWORD).status_code, 200)

    def test_the_admin_cannot_be_deactivated(self):
        r = self.patch(self.login(self.admin), "admin_user", {"is_active": False}, user_id=self.admin.pk)
        self.assertEqual(r.status_code, 403)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

    def test_is_active_must_be_a_boolean(self):
        r = self.patch(self.login(self.admin), "admin_user", {"is_active": "no"}, user_id=self.seeker.pk)
        self.assertEqual(r.status_code, 400)

    def test_close_and_reopen_a_job(self):
        c = self.login(self.admin)
        self.assertEqual(self.patch(c, "admin_job", {"status": "closed"}, job_id=self.job.pk).status_code, 200)
        self.job.refresh_from_db()
        self.assertEqual(self.job.status, "closed")
        self.assertEqual(self.patch(c, "admin_job", {"status": "active"}, job_id=self.job.pk).status_code, 200)
        self.assertEqual(self.patch(c, "admin_job", {"status": "nope"}, job_id=self.job.pk).status_code, 400)

    def test_cannot_reopen_a_job_whose_date_passed(self):
        Job.objects.filter(pk=self.job.pk).update(status="closed", work_date=date.today() - timedelta(days=1))
        r = self.patch(self.login(self.admin), "admin_job", {"status": "active"}, job_id=self.job.pk)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (409, "work_date_passed"))

    def test_deleting_a_job_removes_its_applications_and_files(self):
        from pathlib import Path
        path = Path(self.app.attachments.get().file.path)
        self.assertTrue(path.exists())
        r = self.login(self.admin).delete(reverse("api:admin_job", kwargs={"job_id": self.job.pk}))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Job.objects.filter(pk=self.job.pk).exists())
        self.assertEqual(Application.objects.count(), 0)
        self.assertFalse(path.exists())
