import json
import logging
import re
import secrets
import unicodedata
from datetime import date, time

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import history
from .services import intent_classifier
from .services.orchestration_client import availability as fetch_availability, exchange, failure

logger = logging.getLogger("webapp")
RID = re.compile(r"[a-zA-Z0-9_.-]{1,100}")


class NotFound(Exception):
    """Conversation inexistante ou appartenant à un autre compte (réponse 404 identique)."""


def not_found(rid):
    # Construit ici : le code NOT_FOUND ne concerne que l'historique de M3, pas le transport vers M4.
    return {"status": "error", "request_id": rid, "error": {
        "code": "NOT_FOUND", "message": "Conversation introuvable.", "retryable": False, "details": {}}}
SERVICES = ("- 📅 **Prendre un rendez-vous** : « Je voudrais un rendez-vous en cardiologie »\n"
            "- 🩺 **Décrire des symptômes** : « J'ai de la fièvre depuis 2 jours »\n"
            "- 💬 **Poser une question de santé** : « Comment prévenir la grippe ? »")
# Salutation seule : présentation fixe, sans appel au modèle. « Comment allez-vous ? »,
# « je suis malade »… sont confiés au modèle, qui répond comme dans une discussion.
GREETING = re.compile(r"(?:(?:bonjour|bonsoir|salut|slt|bjr|hello|hi|hey|coucou|salam|"
                      r"madame|monsieur|orya|tout le monde|a vous|a tous)\W*)+")
WELCOME = ("Bonjour et bienvenue ! 👋 Je suis votre assistant de santé. Je peux vous aider à :\n"
           + SERVICES + "\n\nQue puis-je faire pour vous ? 😊")
CLARIFY = ("🤔 Je suis votre assistant de santé et je n'ai pas bien compris votre demande. "
           "Je peux vous aider à :\n" + SERVICES + "\n\nPouvez-vous préciser ce que vous souhaitez ?")


def plain(text):
    return " ".join("".join(c for c in unicodedata.normalize("NFD", text.casefold())
                            if not unicodedata.combining(c)).split())


PARAMS = {"contact":254, "patient_name":150, "doctor":150, "specialty":150,
          "preferred_date":10, "preferred_time":5, "preferred_period":10, "reason":500}


def health(request):
    return JsonResponse({"status":"ok"})


def prepare(body, rid, context=None):
    if set(body) - {"message", "request_id", "parameters", "answer", "diagnosis_state"}:
        raise ValueError
    if "message" in body and (not isinstance(body["message"], str) or not 0 < len(body["message"].strip()) <= 2000):
        raise ValueError
    if "diagnosis_state" in body or "answer" in body:
        state, answer = body["diagnosis_state"], body["answer"]
        if (not isinstance(state, str) or not state.strip() or state.strip() != state or len(state)>4096
                or not isinstance(answer, dict) or set(answer) != {"question_id","value"}
                or not isinstance(answer["question_id"], str) or not answer["question_id"].strip()
                or type(answer["value"]) not in (str, int, float) or not str(answer["value"]).strip()
                or "parameters" in body):
            raise ValueError
        return dict(request_id=rid, intent="symptom_question", message="Réponse",
                    diagnosis_state=state, answer=answer)
    msg = body["message"]
    params = body.get("parameters", {})
    if not isinstance(msg, str) or not msg.strip() or len(msg)>2000 or not isinstance(params, dict):
        raise ValueError
    for key, value in params.items():
        if key not in PARAMS or not isinstance(value, str) or len(value)>PARAMS[key]:
            raise ValueError
        if key == "preferred_date":
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        if key == "preferred_time":
            time.fromisoformat(value)
            if not re.fullmatch(r"[0-9]{2}:(00|30)", value):
                raise ValueError
        if key == "preferred_period" and value not in ("morning","afternoon","evening"):
            raise ValueError
    if GREETING.fullmatch(plain(msg)):
        return dict(intent="unknown", clarification=WELCOME)
    result = intent_classifier.classify_intent(msg, context=context)
    if (result["intent"] not in ("appointment","symptom_question","general_question")
            or result.get("is_ambiguous") or result["confidence"] < settings.INTENT_CONFIDENCE_THRESHOLD):
        clarification = result.get("reply") or CLARIFY
        if result.get("clarification_question") == intent_classifier.NO_CHANGE:
            clarification = intent_classifier.NO_CHANGE
        return dict(intent="unknown", clarification=clarification)
    return dict(request_id=rid, intent=result["intent"], message=msg, parameters=params)


def respond(rid, status, obj):
    logger.info("request_id=%s status=%s", rid, status)
    return JsonResponse(obj, status=status, headers={"X-Request-ID":rid, "Cache-Control":"no-store"})


def header_rid(request):
    header = request.headers.get("X-Request-ID", "")
    return header if RID.fullmatch(header) else "req-" + secrets.token_hex(4)


def unauthorized(request):
    # Refus avant toute lecture du corps : rien n'est classé, enregistré ni transmis à M4.
    rid = header_rid(request)
    return respond(rid, 401, failure(rid, 401))


# Exempté de CSRF : seul application/json est accepté (impossible sans CORS
# depuis un autre site) et le cookie de session est SameSite=Lax.
@csrf_exempt
def messages(request):
    if not request.user.is_authenticated:
        return unauthorized(request)
    rid = "req-" + secrets.token_hex(4)
    conversation = None
    try:
        if request.method != "POST" or request.content_type != "application/json" or len(request.body)>32768:
            raise ValueError
        body = json.loads(request.body.decode("utf8"), parse_constant=lambda _: None)
        if not isinstance(body, dict):
            raise ValueError
        candidate = request.headers.get("X-Request-ID") or body.get("request_id", rid)
        if not isinstance(candidate,str) or not RID.fullmatch(candidate):
            raise ValueError
        rid = candidate
        if "conversation_id" in body:
            conversation = history.owned(request.user, body.pop("conversation_id"))
            if conversation is None:
                raise NotFound
        payload = prepare(body, rid, history.context(conversation))
        if payload["intent"] == "unknown":
            status, obj = 200, dict(status="success", type="clarification", request_id=rid,
                disclaimer_required=False, data={"message":payload["clarification"]})
        else:
            status, obj = exchange(payload)
    except NotFound:
        status, obj = 404, not_found(rid)
    except (ValueError, TypeError, KeyError, RecursionError):
        status, obj = 400, failure(rid,400)
    except Exception:
        status, obj = 500, failure(rid,500)
    # Historique : seulement les échanges réussis ; une réponse de diagnostic sans conversation
    # n'en crée pas. Un échec d'enregistrement ne change pas la réponse.
    if (status == 200 and obj.get("status") == "success" and obj.get("type")
            and (conversation is not None or "message" in body)):
        text = body["message"] if "message" in body else str(body["answer"]["value"])
        if body.get("parameters"):
            text = history.booking_text(body["parameters"])
        try:
            obj["conversation_id"] = str(history.record(request.user, conversation, text, obj).id)
        except Exception:
            logger.error("request_id=%s history_error=1", rid)
    return respond(rid, status, obj)


@csrf_exempt
def conversations(request):
    if not request.user.is_authenticated:
        return unauthorized(request)
    rid = header_rid(request)
    if request.method != "GET":
        return respond(rid, 400, failure(rid, 400))
    return respond(rid, 200, {"status": "success", "request_id": rid,
                              "data": {"conversations": history.listing(request.user)}})


# DELETE n'est pas une méthode « simple » : un autre site ne peut l'envoyer sans CORS.
@csrf_exempt
def conversation(request, cid):
    if not request.user.is_authenticated:
        return unauthorized(request)
    rid = header_rid(request)
    if request.method not in ("GET", "DELETE"):
        return respond(rid, 400, failure(rid, 400))
    item = history.owned(request.user, cid)
    if item is None:
        return respond(rid, 404, not_found(rid))
    if request.method == "DELETE":
        item.delete()
        return respond(rid, 200, {"status": "success", "request_id": rid, "data": {"deleted": True}})
    return respond(rid, 200, {"status": "success", "request_id": rid, "data": history.detail(item)})


def availability(request):
    """Créneaux libres d'une journée, pour le formulaire de rendez-vous du chatbot."""
    if not request.user.is_authenticated:
        return unauthorized(request)
    rid = header_rid(request)
    query = request.GET
    try:
        if request.method != "GET" or set(query.keys()) - {"date", "specialty", "doctor"}:
            raise ValueError
        day = date.fromisoformat(query["date"])
        params = {"date_from": day.isoformat(), "date_to": day.isoformat(), "limit": 100}
        for key in ("specialty", "doctor"):
            value = query.get(key, "").strip()
            if len(value) > PARAMS[key]:
                raise ValueError
            if value:
                params[key] = value
    except (KeyError, ValueError):
        return respond(rid, 400, failure(rid, 400))
    status, obj = fetch_availability(rid, params)
    return respond(rid, status, obj)
