import json
import logging
import re
import secrets
from datetime import date, time

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .services import intent_classifier
from .services.orchestration_client import exchange, failure

logger = logging.getLogger("webapp")
PARAMS = {"contact":254, "patient_name":150, "doctor":150, "specialty":150,
          "preferred_date":10, "preferred_time":5, "preferred_period":10, "reason":500}


def health(request):
    return JsonResponse({"status":"ok"})


def prepare(body, rid):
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
    result = intent_classifier.classify_intent(msg)
    if (result["intent"] not in ("appointment","symptom_question","general_question")
            or result.get("is_ambiguous") or result["confidence"] < settings.INTENT_CONFIDENCE_THRESHOLD):
        clarification = "Pouvez-vous préciser votre demande ?"
        if result.get("clarification_question") == intent_classifier.NO_CHANGE:
            clarification = intent_classifier.NO_CHANGE
        return dict(intent="unknown", clarification=clarification)
    return dict(request_id=rid, intent=result["intent"], message=msg, parameters=params)


# Exempté de CSRF : seul application/json est accepté (impossible sans CORS
# depuis un autre site) et le cookie de session est SameSite=Lax.
@csrf_exempt
def messages(request):
    rid = "req-" + secrets.token_hex(4)
    if not request.user.is_authenticated:
        # Refus avant toute lecture du corps : rien n'est classé ni transmis à M4.
        header = request.headers.get("X-Request-ID", "")
        if re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", header):
            rid = header
        logger.info("request_id=%s status=%s", rid, 401)
        return JsonResponse(failure(rid, 401), status=401,
                            headers={"X-Request-ID": rid, "Cache-Control": "no-store"})
    try:
        if request.method != "POST" or request.content_type != "application/json" or len(request.body)>32768:
            raise ValueError
        body = json.loads(request.body.decode("utf8"), parse_constant=lambda _: None)
        if not isinstance(body, dict):
            raise ValueError
        candidate = request.headers.get("X-Request-ID") or body.get("request_id", rid)
        if not isinstance(candidate,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,100}", candidate):
            raise ValueError
        rid = candidate
        payload = prepare(body, rid)
        if payload["intent"] == "unknown":
            status, obj = 200, dict(status="success", type="clarification", request_id=rid,
                disclaimer_required=False, data={"message":payload["clarification"]})
        else:
            status, obj = exchange(payload)
    except (ValueError, TypeError, KeyError, RecursionError):
        status, obj = 400, failure(rid,400)
    except Exception:
        status, obj = 500, failure(rid,500)
    logger.info("request_id=%s status=%s", rid, status)
    return JsonResponse(obj, status=status, headers={"X-Request-ID":rid, "Cache-Control":"no-store"})
