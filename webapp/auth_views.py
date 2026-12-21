"""Inscription, connexion et déconnexion des utilisateurs de la plateforme.

L'identité reste dans M3 : rien n'est transmis à M4 ni aux services internes.
"""
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods


class Connexion(LoginView):
    template_name = "webapp/connexion.html"
    redirect_authenticated_user = True


class Deconnexion(LogoutView):
    """Déconnexion par POST uniquement (protégée par le jeton CSRF)."""


@sensitive_post_parameters("password1", "password2")
@require_http_methods(["GET", "POST"])
def inscription(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = UserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect("home")
    return render(request, "webapp/inscription.html", {"form": form})
