"""Crée ou met à jour le compte de démonstration (données fictives).

Lit M3_DEMO_USERNAME et M3_DEMO_PASSWORD. Sans ces deux variables, ne fait rien.
Le mot de passe de l'environnement fait foi : il est réappliqué à chaque démarrage.
N'affiche jamais le mot de passe.
"""
import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Crée ou met à jour le compte de démonstration à partir de l'environnement."

    def handle(self, *args, **options):
        username = os.getenv("M3_DEMO_USERNAME", "").strip()
        password = os.getenv("M3_DEMO_PASSWORD", "")
        if not username or not password:
            self.stdout.write("Compte de démonstration : non configuré.")
            return
        user, created = get_user_model().objects.get_or_create(username=username)
        user.set_password(password)
        user.is_active = True
        user.save()
        self.stdout.write("Compte de démonstration : %s." % ("créé" if created else "mis à jour"))
