import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the configured initial user without overwriting an existing account."

    def handle(self, *args, **options):
        username = os.getenv("DEMO_USERNAME")
        password = os.getenv("DEMO_PASSWORD")
        if not username or not password:
            raise CommandError("DEMO_USERNAME and DEMO_PASSWORD must be configured")
        if len(password) < 12:
            raise CommandError("DEMO_PASSWORD must contain at least 12 characters")

        user_model = get_user_model()
        if user_model.objects.filter(username=username).exists():
            self.stdout.write("Bootstrap user already exists; leaving its credentials unchanged.")
            return

        user_model.objects.create_user(username=username, password=password)
        self.stdout.write(self.style.SUCCESS("Bootstrap user created."))
