"""Create the one and only Raket administrator account.

    python manage.py create_admin --email you@example.com --name "Your Name"

The password is asked for (hidden). For scripts, set RAKET_ADMIN_PASSWORD instead.
Running it again does nothing but explain who the admin already is: the database
refuses a second administrator (see ``Profile`` constraints).
"""
import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction

from accounts.models import Profile

User = get_user_model()


class Command(BaseCommand):
    help = "Create the single Raket administrator account."

    def add_arguments(self, parser):
        parser.add_argument("--email", help="Sign-in email for the admin.")
        parser.add_argument("--name", default="Raket Admin", help="Display name.")

    def handle(self, *args, **options):
        existing = Profile.objects.filter(role=Profile.Role.ADMIN).select_related("user").first()
        if existing:
            raise CommandError(
                f"The admin account already exists ({existing.user.email or existing.user.get_username()}). "
                "Raket has one admin only. To change its password run: "
                f"python manage.py changepassword {existing.user.get_username()}"
            )

        email = (options["email"] or input("Admin email: ")).strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError("Enter a valid email address.")
        if User.objects.filter(username__iexact=email).exists() or User.objects.filter(email__iexact=email).exists():
            raise CommandError(f"An account with {email} already exists. Use a different email for the admin.")

        password = os.environ.get("RAKET_ADMIN_PASSWORD")
        if not password:
            password = getpass.getpass("Password: ")
            if password != getpass.getpass("Password (again): "):
                raise CommandError("Passwords do not match.")
        try:
            validate_password(password, user=User(username=email, email=email))
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))

        name = options["name"].strip() or "Raket Admin"
        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                first_name=name[:150],
                is_staff=True,
                is_superuser=True,
            )
            Profile.objects.create(user=user, role=Profile.Role.ADMIN, full_name=name[:150])
        self.stdout.write(self.style.SUCCESS(f"Admin account created. Sign in at /signin/ with {email}."))
