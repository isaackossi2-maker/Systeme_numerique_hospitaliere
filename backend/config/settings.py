"""
Réglages Django de la plateforme Hôpital Saint-Charles.

Principe (énoncé, section 5.1) : AUCUN secret dans le code.
Toute la configuration vient de variables d'environnement, injectées par
docker-compose (.env, jamais versionné) en développement et par Vault /
External Secrets en production.
"""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(nom, defaut=None, obligatoire=False):
    valeur = os.environ.get(nom, defaut)
    if obligatoire and not valeur:
        raise ImproperlyConfigured(f"La variable d'environnement {nom} est obligatoire.")
    return valeur


# --- Sécurité -----------------------------------------------------------------
SECRET_KEY = env("DJANGO_SECRET_KEY", obligatoire=True)
DEBUG = env("DJANGO_DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [h for h in env("DJANGO_ALLOWED_HOSTS", "").split(",") if h]

# --- Applications -------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",   # contraintes d'exclusion (rendez-vous)
    "rest_framework",
    "drf_spectacular",           # documentation OpenAPI 3 générée
    "corsheaders",
    # Nos applications, une par domaine fonctionnel.
    # L'ordre suit les dépendances : les apps du bas dépendent de celles du haut.
    "apps.etablissement",   # services et lits
    "apps.comptes",         # utilisateurs et rôles
    "apps.patients",        # identité des patients
    "apps.referentiel",     # catalogue des médicaments et principes actifs
    "apps.admissions",      # séjours, attribution des lits, équipe de soins
    "apps.dme",             # dossier médical électronique
    "apps.stocks",          # inventaire, lots, mouvements
    "apps.audit",           # journal d'audit, historique, bris de verre
    "apps.rendezvous",      # calendrier et télémédecine
    "apps.portail",         # consentements et droits Loi 25
    "apps.conformite",      # incidents et conservation
    "apps.tableau",         # indicateurs agrégés de la direction
]

AUTH_USER_MODEL = "comptes.Utilisateur"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.commun.securite.EntetesSecuriteMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Base de données ----------------------------------------------------------
# Exemple : DATABASE_URL=postgres://app:motdepasse@db:5432/saint_charles
DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", obligatoire=True),
        conn_max_age=60,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Langue et fuseau horaire ---------------------------------------------------
LANGUAGE_CODE = "fr-ca"
LANGUAGES = [("fr", "Français"), ("en", "English")]
TIME_ZONE = "America/Toronto"   # heure du Québec
USE_I18N = True
USE_TZ = True                   # toutes les dates sont stockées en UTC

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API REST (Django REST Framework) -------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.comptes.authentification.AuthentificationKeycloak"],
    # Refus par défaut : une vue doit déclarer explicitement ses permissions.
    "DEFAULT_PERMISSION_CLASSES": ["apps.commun.permissions.PermissionMatrice"],
    "EXCEPTION_HANDLER": "apps.commun.exceptions.gestionnaire_exceptions",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    # Limitation du débit (section 5.5) : freine le moissonnage et la force brute.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("LIMITE_ANONYME", "30/min"),
        "user": env("LIMITE_UTILISATEUR", "600/min"),
        # Codes d'activation : 5 essais par heure et par compte (empêche de deviner un code).
        "activation": env("LIMITE_ACTIVATION", "5/hour"),
    },
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

SPECTACULAR_SETTINGS = {
    "TITLE": "API Hôpital Saint-Charles",
    "DESCRIPTION": "API REST de la plateforme numérique. Données de démonstration FICTIVES.",
    "VERSION": "1.0.0",
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "COMPONENT_SPLIT_REQUEST": True,
}

# --- OpenID Connect (Keycloak) ----------------------------------------------------
# L'émetteur (iss) est l'URL PUBLIQUE vue par le navigateur ; les clés publiques
# (JWKS) peuvent être lues par le réseau interne (http://keycloak:8080).
OIDC_ISSUER = env("OIDC_ISSUER", "http://localhost:8080/realms/saint-charles")
OIDC_JWKS_URL = env("OIDC_JWKS_URL", f"{OIDC_ISSUER}/protocol/openid-connect/certs")
OIDC_AUDIENCE = env("OIDC_AUDIENCE", "saint-charles-api")

# --- Administration des comptes dans Keycloak (compte de service) -------------------
# Utilisé pour inviter le personnel, gérer les rôles et finaliser l'inscription des patients.
KEYCLOAK_ADMIN_URL = env("KEYCLOAK_ADMIN_URL", "http://localhost:8080")
KEYCLOAK_REALM = env("KEYCLOAK_REALM", "saint-charles")
KEYCLOAK_ADMIN_CLIENT_ID = env("KEYCLOAK_ADMIN_CLIENT_ID", "saint-charles-admin-api")
KEYCLOAK_ADMIN_CLIENT_SECRET = env("KEYCLOAK_ADMIN_CLIENT_SECRET", "")
KEYCLOAK_CLIENT_WEB = env("KEYCLOAK_CLIENT_WEB", "saint-charles-web")

# --- Inscription des patients -----------------------------------------------------------
CODE_ACTIVATION_DUREE_JOURS = int(env("CODE_ACTIVATION_DUREE_JOURS", "7"))

# --- Chiffrement applicatif (section 5.1) -----------------------------------------
# Format : "v1:<clé 32 octets en base64>,v2:<...>"   (plusieurs = rotation)
CHIFFREMENT_CLES = env("CHIFFREMENT_CLES", obligatoire=True)
CHIFFREMENT_CLE_ACTIVE = env("CHIFFREMENT_CLE_ACTIVE", "v1")
EMPREINTE_CLE = env("EMPREINTE_CLE", obligatoire=True)

# --- Cache et files (Redis) -------------------------------------------------------
REDIS_URL = env("REDIS_URL", "")
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TASK_ALWAYS_EAGER = not REDIS_URL       # sans Redis (tests), les tâches s'exécutent tout de suite
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "rappels-rendez-vous": {"task": "apps.rendezvous.taches.envoyer_rappels", "schedule": 15 * 60},
    "demandes-loi25-echeances": {"task": "apps.portail.taches.signaler_echeances", "schedule": 24 * 3600},
    "revue-bris-de-verre": {"task": "apps.audit.taches.rapport_hebdomadaire_bris_de_verre",
                            "schedule": 7 * 24 * 3600},
}

# --- Courriel ---------------------------------------------------------------------
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "1025"))
EMAIL_USE_TLS = env("EMAIL_USE_TLS", "false").lower() == "true"
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Hôpital Saint-Charles <ne-pas-repondre@saint-charles.example>")
COURRIEL_GESTIONNAIRE_STOCKS = env("COURRIEL_GESTIONNAIRE_STOCKS", "stocks@saint-charles.example")
COURRIEL_RPRP = env("COURRIEL_RPRP", "vie-privee@saint-charles.example")
URL_PORTAIL = env("URL_PORTAIL", "http://localhost:5173")

# --- Télémédecine -----------------------------------------------------------------
# En production : instance Jitsi AUTO-HÉBERGÉE au Canada (section 12).
JITSI_URL = env("JITSI_URL", "https://meet.jit.si")

# --- Accès d'urgence --------------------------------------------------------------
BRIS_DE_VERRE_DUREE_MINUTES = int(env("BRIS_DE_VERRE_DUREE_MINUTES", "60"))

# --- CORS et proxys ---------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [o for o in env("CORS_ORIGINES", "http://localhost:5173").split(",") if o]
NUM_PROXIES = int(env("NUM_PROXIES", "0"))

# --- Durcissement HTTPS (actif hors développement) ---------------------------------
if not DEBUG:
    SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT", "true").lower() == "true"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 63072000          # 2 ans
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SECURE_REDIRECT_EXEMPT = [r"^health$", r"^ready$"]   # sondes Kubernetes en HTTP interne

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": env("NIVEAU_JOURNAL", "INFO")},
}
