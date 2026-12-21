#!/bin/sh
# Prépare la base des comptes (volume /app/var) puis lance la commande du conteneur.
set -eu
python manage.py migrate --noinput
python manage.py creer_compte_demo
exec "$@"
