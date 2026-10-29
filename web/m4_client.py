"""
ROLE : Client HTTP vers M4 : POST /v1/orchestrate avec X-Request-ID et X-Internal-Token; délai M4_TIMEOUT_S ; 
traduit connexion refusée → SERVICE_UNAVAILABLE, délai → SERVICE_TIMEOUT, 
réponse hors contrat → INVALID_SERVICE_RESPONSE; aucun réessai sur un rendez-vous.

SQUELETTE D'ARCHITECTURE : aucune logique ici. 
À implémenter par le membre responsable.
"""
