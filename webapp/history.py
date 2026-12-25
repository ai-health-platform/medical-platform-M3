"""Enregistrement et lecture de l'historique des conversations d'un compte."""
import re
import uuid

from django.db import transaction

from .models import Conversation, Message

TITLE_CHARS = 60
LIST_LIMIT = 100


def owned(user, raw_id):
    """Conversation de cet utilisateur, ou None (inexistante ou appartenant à un autre compte)."""
    if not isinstance(raw_id, str):
        raise ValueError
    try:
        cid = uuid.UUID(raw_id)
    except ValueError:
        return None
    return Conversation.objects.filter(user=user, id=cid).first()


def title_for(text):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= TITLE_CHARS else text[:TITLE_CHARS - 1].rstrip() + "…"


def public_reply(obj):
    """Réponse telle qu'affichée, sans le jeton opaque du diagnostic."""
    data = {k: v for k, v in (obj.get("data") or {}).items() if k != "diagnosis_state"}
    return {"type": obj["type"], "disclaimer_required": obj.get("disclaimer_required", False), "data": data}


def booking_text(parameters):
    """Texte enregistré pour un envoi du formulaire de rendez-vous (sans le contact)."""
    parts = []
    if parameters.get("patient_name"):
        parts.append("Nom : " + parameters["patient_name"])
    if parameters.get("preferred_date"):
        slot = "Rendez-vous : " + parameters["preferred_date"]
        if parameters.get("preferred_time"):
            slot += " à " + parameters["preferred_time"]
        if parameters.get("doctor"):
            slot += " avec " + parameters["doctor"]
        parts.append(slot)
    elif parameters.get("specialty"):
        parts.append("Spécialité : " + parameters["specialty"])
    return " · ".join(parts) or "Formulaire de rendez-vous envoyé"


@transaction.atomic
def record(user, conversation, user_text, obj):
    if conversation is None:
        conversation = Conversation.objects.create(user=user, title=title_for(user_text))
    Message.objects.create(conversation=conversation, role="user", kind="text",
                           content={"text": user_text})
    Message.objects.create(conversation=conversation, role="assistant", kind=obj["type"],
                           content=public_reply(obj))
    conversation.save(update_fields=["updated_at"])
    return conversation


def shown_text(message):
    """Texte lisible d'un message enregistré (sans formulaire ni jeton)."""
    content = message.content or {}
    if message.role == "user":
        return content.get("text", "")
    data = content.get("data") or {}
    question = data.get("next_question") or {}
    return (data.get("message") or data.get("answer") or data.get("emergency_message")
            or (question.get("text") if isinstance(question, dict) else "") or "")


def context(conversation, turns=4):
    """Derniers échanges [(role, texte)], du plus ancien au plus récent, pour le classifieur."""
    if conversation is None:
        return []
    last = list(conversation.messages.order_by("-created_at", "-id")[:turns])
    return [(m.role, shown_text(m)) for m in reversed(last) if shown_text(m)]


def summary(conversation):
    return {"id": str(conversation.id), "title": conversation.title,
            "updated_at": conversation.updated_at.isoformat()}


def listing(user):
    return [summary(c) for c in Conversation.objects.filter(user=user)[:LIST_LIMIT]]


def detail(conversation):
    return dict(summary(conversation), messages=[
        {"role": m.role, "type": m.kind, "content": m.content, "created_at": m.created_at.isoformat()}
        for m in conversation.messages.all()])
