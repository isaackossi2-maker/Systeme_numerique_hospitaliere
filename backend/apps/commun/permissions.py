"""
Matrice des rôles et permissions (énoncé, section 4), traduite en code.

C'est LE fichier de référence du contrôle d'accès. Trois principes :

1. Refus par défaut : une action absente de la matrice est INTERDITE à tous.
   Une vue qui oublie de déclarer sa permission renvoie 403, jamais 200.
2. Vérifié par l'API à CHAQUE requête (section 3.1) : l'interface peut
   masquer des boutons, mais c'est ici que la décision se prend.
3. Rôles, jamais d'individus : les permissions découlent des rôles.

Les permissions « Le sien / Les siens / Publiés » du rôle Patient sont
gérées par les vues du portail, qui ne renvoient QUE les données du patient
connecté (filtrage par propriétaire, voir apps/portail/views.py).
"""
from rest_framework.permissions import BasePermission

from apps.comptes.models import Role

A, ADM, MED, INF, STK, DIR, PAT, RP = (
    Role.ADMIN_TI, Role.ADMISSION, Role.MEDECIN, Role.INFIRMIER,
    Role.STOCKS, Role.DIRECTION, Role.PATIENT, Role.RPRP,
)

MATRICE: dict[str, set[str]] = {
    # --- Comptes et audit -----------------------------------------------------
    "comptes.gerer":            {A},
    "audit.consulter":          {A, RP},
    # --- Identité du patient --------------------------------------------------
    "patients.lire":            {ADM, MED, INF},
    "patients.ecrire":          {ADM, MED},
    "patients.activation_portail": {ADM},       # remettre un code d'activation du portail
    # --- Admissions et lits ---------------------------------------------------
    "admissions.lire":          {ADM, MED, INF},
    "admissions.gerer":         {ADM},          # admettre, transférer
    "admissions.conge":         {ADM, MED},     # le médecin peut donner congé
    "lits.lire":                {ADM, MED, INF},
    # --- DME ------------------------------------------------------------------
    "notes.lire":               {MED, INF},
    "notes.ecrire":             {MED},
    "diagnostics.lire":         {MED, INF},
    "diagnostics.ecrire":       {MED},
    "antecedents.lire":         {MED, INF},
    "antecedents.ecrire":       {MED},
    "allergies.lire":           {MED, INF},
    "allergies.ecrire":         {MED, INF},     # l'infirmière documente souvent les allergies à l'accueil
    "soins.lire":               {MED, INF},
    "soins.ecrire":             {INF},
    "prescriptions.lire":       {MED, INF},
    "prescriptions.ecrire":     {MED},
    "administrations.ecrire":   {INF},
    "resultats.lire":           {MED, INF},
    "resultats.ecrire":         {MED},          # inclut la publication au patient
    # --- Rendez-vous ----------------------------------------------------------
    "rendezvous.lire":          {ADM, MED},
    "rendezvous.gerer":         {ADM, MED},
    # --- Stocks ---------------------------------------------------------------
    "stocks.lire":              {STK, INF},
    "stocks.ecrire":            {STK},
    # --- Consentements --------------------------------------------------------
    "consentements.lire":       {ADM, MED, INF},
    "consentements.saisir":     {ADM},          # formulaire papier signé
    # --- Tableau de bord ------------------------------------------------------
    "tableau.complet":          {DIR},
    "tableau.stocks":           {DIR, STK},
    # --- Bris de verre et conformité ------------------------------------------
    "bris_de_verre.declencher": {MED, INF},
    "bris_de_verre.reviser":    {RP},
    "demandes.traiter":         {RP},
    "incidents.gerer":          {RP},
    "conservation.gerer":       {RP},
    # --- Portail (le filtrage « le sien » est fait par les vues) --------------
    "portail.patient":          {PAT},
}


def a_permission(utilisateur, permission: str) -> bool:
    if not utilisateur or not utilisateur.is_authenticated:
        return False
    roles_autorises = {r.value if hasattr(r, "value") else r for r in MATRICE.get(permission, set())}
    return bool(roles_autorises & utilisateur.roles)


class PermissionMatrice(BasePermission):
    """
    Permission DRF générique. Chaque vue déclare, par action :

        permissions_par_action = {"list": "notes.lire", "create": "notes.ecrire"}

    Une action non déclarée => refus (principe 1).
    """

    message = "Votre rôle ne permet pas cette action."

    def has_permission(self, request, view):
        table = getattr(view, "permissions_par_action", {})
        action = getattr(view, "action", None) or request.method.lower()
        permission = table.get(action)
        if permission is None:
            return False
        # Une action peut accepter plusieurs permissions (« l'une OU l'autre »).
        permissions = (permission,) if isinstance(permission, str) else tuple(permission)
        request.permission_verifiee = "|".join(permissions)
        return any(a_permission(request.user, p) for p in permissions)


class EstAuthentifie(BasePermission):
    """Pour les rares vues ouvertes à tout utilisateur connecté (ex. « qui suis-je ? »)."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)
