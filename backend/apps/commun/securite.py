"""
En-têtes de sécurité HTTP (section 5.5) et sondes de santé (section 9.1).
"""
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse


class EntetesSecuriteMiddleware:
    """
    L'API ne sert que du JSON : la politique CSP la plus stricte possible.
    (Le front-end React a sa propre CSP, servie par NGINX.)
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        reponse = self.get_response(request)
        if request.path.startswith("/api/docs") or request.path.startswith("/admin"):
            # Swagger UI et l'admin Django ont besoin de leurs scripts et styles.
            reponse.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' cdn.jsdelivr.net; "
                "script-src 'self' 'unsafe-inline' cdn.jsdelivr.net; frame-ancestors 'none'",
            )
        else:
            reponse.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        reponse.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        reponse.setdefault("Cache-Control", "no-store")   # jamais de données de santé en cache navigateur
        return reponse


def sante(request):
    """Liveness : le processus répond. Kubernetes le redémarre sinon."""
    return JsonResponse({"statut": "ok"})


def pret(request):
    """Readiness : les dépendances répondent. Kubernetes n'envoie pas de trafic sinon."""
    erreurs = {}
    try:
        with connection.cursor() as curseur:
            curseur.execute("SELECT 1")
    except Exception as exc:  # noqa: BLE001
        erreurs["base_de_donnees"] = type(exc).__name__
    try:
        cache.set("sonde-pret", 1, 5)
    except Exception as exc:  # noqa: BLE001
        erreurs["cache"] = type(exc).__name__
    return JsonResponse({"statut": "ko" if erreurs else "ok", "erreurs": erreurs}, status=503 if erreurs else 200)
