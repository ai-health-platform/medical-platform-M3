"""Variables communes aux gabarits."""
import hashlib
from functools import lru_cache
from pathlib import Path

from django.conf import settings

STATIQUES = Path(__file__).resolve().parent / "static" / "webapp"


@lru_cache(maxsize=1)
def version_statique():
    """Empreinte des feuilles de style et scripts : change à chaque modification,
    pour que les navigateurs rechargent les fichiers au lieu de garder l'ancienne version."""
    empreinte = hashlib.sha256()
    for nom in ("style.css", "public.css", "script.js", "public.js"):
        try:
            empreinte.update((STATIQUES / nom).read_bytes())
        except OSError:
            pass
    return empreinte.hexdigest()[:10]


def nom_affiche(user):
    """Nom court pour saluer : la partie avant @ si l'identifiant est une adresse e-mail."""
    if not getattr(user, "is_authenticated", False):
        return ""
    nom = user.get_username()
    return nom.split("@", 1)[0] or nom


def plateforme(request):
    """Nom de la plateforme (M3_PLATFORM_NAME), nom affiché et version des fichiers statiques."""
    return {"plateforme_nom": settings.PLATFORM_NAME,
            "nom_affiche": nom_affiche(getattr(request, "user", None)),
            "version_statique": version_statique()}
