"""Historique des conversations, propre à chaque compte (données fictives en démonstration).

On enregistre le texte affiché : le message de l'utilisateur et la réponse publique de M3.
Jamais le jeton opaque diagnosis_state : un diagnostic interrompu ne se reprend pas.
Volontairement absent de l'admin Django.
"""
import uuid

from django.conf import settings
from django.db import models


class Conversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="conversations")
    title = models.CharField(max_length=80)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [models.Index(fields=["user", "-updated_at"])]


class Message(models.Model):
    ROLES = [("user", "Utilisateur"), ("assistant", "Assistant")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=ROLES)
    # user : "text" ; assistant : type de la réponse publique (answer, appointment, ...).
    kind = models.CharField(max_length=20)
    content = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
