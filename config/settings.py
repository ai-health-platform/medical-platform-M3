
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# ==================================================
# CONFIGURATION GENERALE
# ==================================================

DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")

if not SECRET_KEY and not DEBUG:
    raise RuntimeError("DJANGO_SECRET_KEY est obligatoire.")

if DEBUG and not SECRET_KEY:
    SECRET_KEY = "dev-only-insecure-key-change-me"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        "DJANGO_ALLOWED_HOSTS",
        "localhost,127.0.0.1"
    ).split(",")
    if host.strip()
]

# ==================================================
# APPLICATIONS
# ==================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",

    # Architecture officielle
    "web.apps.WebConfig",

    # Ancienne application conservée temporairement
    "webapp",
]

# ==================================================
# MIDDLEWARE
# ==================================================

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# ==================================================
# TEMPLATES
# ==================================================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "webapp.context_processors.plateforme",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# ==================================================
# BASE DE DONNEES
# ==================================================

# Comptes et sessions de M3 uniquement. En conteneur, M3_DB_PATH pointe vers
# un volume (/app/var) pour que les comptes survivent à une recréation.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("M3_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {"timeout": 20},
    }
}

# ==================================================
# AUTHENTIFICATION
# ==================================================

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Nom affiché de la plateforme (pages publiques). Le logo est webapp/static/webapp/marque/logo.svg.
PLATFORM_NAME = os.getenv("M3_PLATFORM_NAME", "").strip() or "Orya"

LOGIN_URL = "connexion"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "connexion"

# Sessions en base : la déconnexion invalide la session côté serveur.
SESSION_ENGINE = "django.contrib.sessions.backends.db"
SESSION_COOKIE_AGE = int(os.getenv("SESSION_COOKIE_AGE_S", "28800"))
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# ==================================================
# LANGUE ET TEMPS
# ==================================================

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "Africa/Casablanca"

USE_I18N = True
USE_TZ = True

# ==================================================
# FICHIERS STATIQUES
# ==================================================

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ==================================================
# CONFIGURATION API REST
# ==================================================

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
}

# ==================================================
# CONFIGURATION CLASSIFICATION D'INTENTION
# ==================================================

INTENT_CONFIDENCE_THRESHOLD = float(
    os.getenv("INTENT_CONFIDENCE_THRESHOLD", "0.55")
)

MAX_CLARIFICATION_TURNS = 2

MAX_MESSAGE_CHARS = int(
    os.getenv("MAX_MESSAGE_CHARS", "2000")
)

# ==================================================
# CONFIGURATION M4
# ==================================================

M4_BASE_URL = os.getenv(
    "M4_BASE_URL",
    "http://m4:8004"
)

M4_INTERNAL_TOKEN = os.getenv(
    "M4_INTERNAL_TOKEN",
    ""
)

M4_TIMEOUT_S = float(
    os.getenv("M4_TIMEOUT_S", "30")
)

# ==================================================
# CONFIGURATION MEDICALE
# ==================================================

MEDICAL_DISCLAIMER_TEXT = os.getenv(
    "MEDICAL_DISCLAIMER_TEXT",
    "Cet assistant ne remplace pas l'avis d'un professionnel de santé."
)

# ==================================================
# CONFIGURATION CORS
# ==================================================

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        ""
    ).split(",")
    if origin.strip()
]

# ==================================================
# DÉPLOIEMENT HTTPS (derrière un proxy inverse)
# ==================================================

# Origines autorisées pour les formulaires (inscription, connexion) servis en HTTPS,
# par exemple "https://orya.example". Vide en local.
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

# M3_HTTPS=1 : le proxy termine TLS et transmet X-Forwarded-Proto.
# Pas de redirection ici : le proxy s'en charge et la sonde de santé reste en HTTP interne.
if os.getenv("M3_HTTPS", "0") == "1":
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "3600"))
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

# ==================================================
# JOURNALISATION
# ==================================================

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,

    "formatters": {
        "standard": {
            "format": "{asctime} {levelname} {name} - {message}",
            "style": "{",
        },
    },

    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
    },

    "loggers": {
        "web": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
        "webapp": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
    },
}
