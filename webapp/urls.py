from django.urls import path
from . import views
from .auth_views import Connexion, Deconnexion, inscription


urlpatterns=[
    path("",views.home, name="home"),
    path("accueil", views.accueil, name="accueil"),
    path("connexion", Connexion.as_view(), name="connexion"),
    path("inscription", inscription, name="inscription"),
    path("deconnexion", Deconnexion.as_view(), name="deconnexion"),
]