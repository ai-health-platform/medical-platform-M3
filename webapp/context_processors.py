"""Variables communes aux gabarits."""
from django.conf import settings


def plateforme(request):
    """Nom de la plateforme, modifiable sans toucher aux gabarits (M3_PLATFORM_NAME)."""
    return {"plateforme_nom": settings.PLATFORM_NAME}
