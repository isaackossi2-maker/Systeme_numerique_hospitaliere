"""
Comptes et rôles.

À terme, l'authentification sera déléguée à Keycloak (OpenID Connect + 2FA) :
Keycloak prouve QUI est l'utilisateur et quels rôles il a ; Django garde un
compte local, lié par `keycloak_id`, pour les clés étrangères (auteur d'une
note, etc.) et pour le lien de soins (service).

Pourquoi un modèle d'utilisateur personnalisé dès le départ ?
La documentation Django le recommande : changer AUTH_USER_MODEL après la
première migration est très pénible. On le crée donc maintenant, même s'il
ajoute peu de champs.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.functional import cached_property


class Role(models.TextChoices):
    """
    Les 7 rôles de l'énoncé (section 2).
    Les permissions découlent des rôles, jamais d'un réglage individuel.
    Les rôles sont stockés comme des groupes Django portant ces noms.
    """

    ADMIN_TI = "admin_ti", "Administrateur TI"
    ADMISSION = "admission", "Agent d'admission"
    MEDECIN = "medecin", "Médecin"
    INFIRMIER = "infirmier", "Infirmier(ère)"
    STOCKS = "stocks", "Gestionnaire des stocks"
    DIRECTION = "direction", "Direction"
    PATIENT = "patient", "Patient"
    # Ajout justifié dans docs/conception : la Loi 25 exige un responsable de
    # la protection des renseignements personnels. Il traite les demandes
    # d'accès/rectification, tient le registre des incidents et révise les
    # bris de verre chaque semaine. Comme la Direction, il ne lit pas le DME.
    RPRP = "rprp", "Responsable de la protection des renseignements personnels"


ROLES_CLINIQUES = {Role.MEDECIN.value, Role.INFIRMIER.value}
ROLES_PERSONNEL = {r.value for r in Role} - {Role.PATIENT.value}


class Utilisateur(AbstractUser):
    # Identifiant du compte dans Keycloak (claim « sub » du jeton OIDC).
    keycloak_id = models.UUIDField(unique=True, null=True, blank=True)

    # Service de rattachement du personnel clinique. Sert au « lien de soins » :
    # par défaut, un clinicien n'accède qu'aux patients de son service ou qui
    # lui sont assignés (énoncé, section 4).
    service = models.ForeignKey(
        "etablissement.Service",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="personnel",
    )

    @cached_property
    def roles(self) -> set[str]:
        # Mis en cache pour la durée de la requête : la permission est vérifiée
        # plusieurs fois par requête, inutile d'interroger la base à chaque fois.
        return set(self.groups.values_list("name", flat=True))

    def definir_roles(self, roles):
        """Remplace les rôles (groupes) de l'utilisateur."""
        from django.contrib.auth.models import Group

        groupes = [Group.objects.get_or_create(name=str(getattr(r, "value", r)))[0] for r in roles]
        self.groups.set(groupes)
        self.__dict__.pop("roles", None)  # invalide le cache

    def a_role(self, role: Role) -> bool:
        return role.value in self.roles
