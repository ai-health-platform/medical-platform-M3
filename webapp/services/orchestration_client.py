"""Transport privé, projection explicite des données publiques."""
import requests
from django.conf import settings

ERRORS = {
    400: ("INVALID_REQUEST", "Demande invalide."),
    401: ("UNAUTHORIZED", "Accès refusé."),
    409: ("BUSINESS_ERROR", "Demande en conflit."),
    422: ("INTENT_NOT_ROUTABLE", "Demande non reconnue."),
    500: ("INTERNAL_ERROR", "Erreur de traitement."),
    502: ("INVALID_SERVICE_RESPONSE", "Réponse invalide."),
    503: ("SERVICE_UNAVAILABLE", "Service temporairement indisponible."),
    504: ("SERVICE_TIMEOUT", "Délai de réponse dépassé."),
}


def failure(rid, status, reason=None):
    code, message = ERRORS[status]
    return {"status": "error", "request_id": rid, "error": {
        "code": code, "message": message, "retryable": status in (503, 504),
        "details": {"reason": reason} if reason == "INVALID_STATE" else {}}}


def project(kind, raw):
    if not isinstance(raw, dict):
        raise ValueError
    if kind != "appointment" and not isinstance(raw.get("disclaimer_required"), bool):
        raise ValueError
    if kind == "appointment":
        outcome = raw["outcome"]
        fields = {"confirmed": "appointment", "needs_information": "missing_fields",
                  "slot_unavailable": "suggested_slots"}
        field = fields[outcome]
        data = {"outcome": outcome}
        keys = ("id", "start", "end", "doctor", "specialty", "order_number", "status")
        def slot(item):
            if not isinstance(item,dict) or any(type(item[k]) not in (str,int) for k in keys if k in item):
                raise ValueError
            return {k: item[k] for k in keys if k in item}
        if outcome == "confirmed":
            data[field] = slot(raw[field])
            if not data[field].get("id"):
                raise ValueError
        elif outcome == "needs_information":
            if not isinstance(raw[field], list) or not all(isinstance(x, str) for x in raw[field]):
                raise ValueError
            data[field] = raw[field]
        else:
            data[field] = [slot(x) for x in raw.get(field, [])]
        return data
    if kind == "answer":
        if not isinstance(raw["answer"], str) or raw["sources"] != [] or not isinstance(raw["fallback"], bool):
            raise ValueError
        # Afficher un avertissement pour toute réponse médicale, même générale.
        return dict(answer=raw["answer"], sources=[], fallback=raw["fallback"],
                    disclaimer_required=raw["disclaimer_required"] or not raw["fallback"])
    if kind not in ("question", "diagnosis"):
        raise ValueError
    data = {k: raw[k] for k in ("state", "questions_asked", "probabilities_calibrated", "disclaimer_required")}
    data["hypotheses"] = [{"disease": h["disease"], "probability": h["probability"]}
                          for h in raw["hypotheses"]]
    if (len(data["hypotheses"]) > 5 or any(not isinstance(h["disease"],str)
            or type(h["probability"]) not in (int,float) or not 0 <= h["probability"] <= 1
            for h in data["hypotheses"])):
        raise ValueError
    if data["state"] == "in_progress" and kind == "question":
        data["diagnosis_state"] = raw["diagnosis_state"]
        data["next_question"] = {k: raw["next_question"][k]
                                 for k in ("text", "options", "question_id", "answer_type")}
        q = data["next_question"]
        if (not all(isinstance(q[k],str) for k in ("text","question_id","answer_type"))
                or not isinstance(q["options"],list) or not all(isinstance(v,str) for v in q["options"])):
            raise ValueError
    elif kind == "diagnosis" and data["state"] in ("emergency", "final"):
        key = "emergency_message" if data["state"] == "emergency" else "stop_reason"
        if not isinstance(raw[key],str):
            raise ValueError
        data[key] = raw[key]
    else:
        raise ValueError
    return data


def exchange(payload):
    rid = payload["request_id"]
    try:
        response = requests.post(settings.M4_BASE_URL.rstrip("/") + "/v1/orchestrate",
            json=payload, headers={"X-Request-ID": rid, "X-Internal-Token": settings.M4_INTERNAL_TOKEN},
            timeout=settings.M4_TIMEOUT_S, allow_redirects=False)
    except requests.Timeout:
        return 504, failure(rid, 504)
    except requests.RequestException:
        return 503, failure(rid, 503)
    try:
        obj = response.json()
        if obj["request_id"] != rid:
            raise ValueError
        status = response.status_code
        if status in ERRORS and obj["status"] == "error" and obj["error"]["code"] == ERRORS[status][0]:
            details = obj["error"].get("details") or {}
            return status, failure(rid, status, details.get("reason"))
        if status != 200 or obj["status"] != "success":
            raise ValueError
        kind = obj["type"]
        data = project(kind, obj["data"]["data"])
        return 200, {"status":"success", "type":kind, "request_id":rid, "data":data,
                     "disclaimer_required":data.get("disclaimer_required", False)}
    except (ValueError, KeyError, TypeError, AttributeError):
        return 502, failure(rid, 502)


SLOT_KEYS = ("date", "start", "end", "doctor", "specialty")


def availability(rid, params):
    """Créneaux libres, lus par M4 dans M1 (lecture seule, aucune donnée patient)."""
    try:
        response = requests.get(settings.M4_BASE_URL.rstrip("/") + "/v1/availability",
            params=params, headers={"X-Request-ID": rid, "X-Internal-Token": settings.M4_INTERNAL_TOKEN},
            timeout=min(settings.M4_TIMEOUT_S, 15), allow_redirects=False)
    except requests.Timeout:
        return 504, failure(rid, 504)
    except requests.RequestException:
        return 503, failure(rid, 503)
    try:
        obj = response.json()
        if obj["request_id"] != rid:
            raise ValueError
        status = response.status_code
        if status in ERRORS and obj["status"] == "error" and obj["error"]["code"] == ERRORS[status][0]:
            return status, failure(rid, status)
        if status != 200 or obj["status"] != "success" or not isinstance(obj["data"]["slots"], list):
            raise ValueError
        slots = []
        for item in obj["data"]["slots"]:
            slot = {k: item[k] for k in SLOT_KEYS}
            if not all(isinstance(v, str) and v for v in slot.values()):
                raise ValueError
            slots.append(slot)
        return 200, {"status": "success", "request_id": rid, "data": {"slots": slots}}
    except (ValueError, KeyError, TypeError, AttributeError):
        return 502, failure(rid, 502)


def send_to_m4(payload):
    """Adaptateur pour le formulaire HTML sans JavaScript."""
    status, obj = exchange(payload)
    if status != 200:
        return obj
    data = obj["data"]
    if obj["type"] == "question":
        q = data["next_question"]
        data.update(view="question", question=q["text"], question_id=q["question_id"],
                    options=[{"id":v, "label":v} for v in q["options"]])
    elif data.get("state") == "final" and data["hypotheses"]:
        data.update(view="hypothesis", hypotheses=[{"label":h["disease"], "estimate":h["probability"]}
                                                    for h in data["hypotheses"]])
    obj["message"] = data.get("answer") or data.get("emergency_message") or data.get("outcome", "")
    return obj
