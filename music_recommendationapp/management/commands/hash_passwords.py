"""Hash any passwords still stored as plain text: python manage.py hash_passwords"""
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand

from music_recommendationapp.models import Admin, Customer
from music_recommendationapp.passwords import is_hashed


class Command(BaseCommand):
    help = "Hashes customer and admin passwords that are still plain text."

    def handle(self, *args, **options):
        for model in (Customer, Admin):
            changed = 0
            for account in model.objects.all():
                if not is_hashed(account.password):
                    account.password = make_password(account.password)
                    account.save(update_fields=["password"])
                    changed += 1
            self.stdout.write(f"{model.__name__}: {changed} password(s) hashed")
