"""Variables communes aux gabarits."""
from django.conf import settings


def nom_affiche(user):
    """Nom court pour saluer : la partie avant @ si l'identifiant est une adresse e-mail."""
    if not getattr(user, "is_authenticated", False):
        return ""
    nom = user.get_username()
    return nom.split("@", 1)[0] or nom


def plateforme(request):
    """Nom de la plateforme, modifiable sans toucher aux gabarits (M3_PLATFORM_NAME), et nom affiché."""
    return {"plateforme_nom": settings.PLATFORM_NAME,
            "nom_affiche": nom_affiche(getattr(request, "user", None))}
