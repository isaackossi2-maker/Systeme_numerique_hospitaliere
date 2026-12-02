"""
Finalisation de l'inscription d'un patient au portail.

1. La personne crée son compte sur la page Keycloak (« S'inscrire »), avec
   vérification de son courriel. Ce compte n'a AUCUN rôle : il ne donne accès à rien.
2. Elle finalise ici, de l'une de deux façons :
     a) elle a déjà un dossier : CODE D'ACTIVATION remis par l'admission + date de naissance ;
     b) elle est nouvelle : elle crée son dossier. Si le NAM existe déjà, c'est refusé
        (sinon n'importe qui pourrait s'approprier le dossier d'un autre en connaissant son NAM).
3. Seulement alors, l'API lui attribue le rôle « patient » dans Keycloak.

Les messages d'erreur sont volontairement NEUTRES : on ne dit jamais « ce code existe
mais la date est fausse », ce qui aiderait quelqu'un à deviner.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from apps.audit.models import EvenementAudit
from apps.commun.chiffrement import empreinte
from apps.commun.journal import journaliser
from apps.commun.permissions import EstAuthentifie
from apps.comptes.keycloak_admin import client_admin
from apps.comptes.models import Role
from apps.patients.models import CodeActivation, Patient
from apps.patients.serializers import PatientSerializer

MESSAGE_CODE = "Code invalide ou expiré, ou date de naissance incorrecte. Vérifiez auprès de l'admission."
MESSAGE_NAM = ("Un dossier existe peut-être déjà à votre nom. Présentez-vous à l'admission (ou appelez-la) "
               "pour obtenir un code d'activation.")


class LimiteActivation(ScopedRateThrottle):
    scope_attr = "throttle_scope"


def verifier_admissible(utilisateur):
    """Seul un compte SANS rôle métier (ou patient non encore relié) peut finaliser une inscription."""
    if utilisateur.roles - {Role.PATIENT.value}:
        raise PermissionDenied("Les comptes du personnel ne s'inscrivent pas au portail patient.")
    if Patient.objects.filter(compte=utilisateur).exists():
        raise PermissionDenied("Votre compte est déjà relié à un dossier.")
    if not utilisateur.keycloak_id:
        raise PermissionDenied("Compte non reconnu par le service d'identité.")


def relier(request, patient: Patient, mode: str):
    """Relie le compte au dossier PUIS donne le rôle patient. Si Keycloak échoue, tout est annulé."""
    patient.compte = request.user
    patient.save(update_fields=["compte", "modifie_le"])
    client_admin().definir_roles(request.user.keycloak_id, [Role.PATIENT])   # en dernier : rollback si échec
    request.user.definir_roles([Role.PATIENT])
    journaliser(request, EvenementAudit.Action.CREATION, "portail.Inscription", patient.pk, patient.pk, mode=mode)


class ActivationSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)
    date_naissance = serializers.DateField()


@api_view(["POST"])
@permission_classes([EstAuthentifie])
@throttle_classes([LimiteActivation])
def activer_avec_code(request):
    verifier_admissible(request.user)
    entree = ActivationSerializer(data=request.data)
    entree.is_valid(raise_exception=True)
    code = CodeActivation.trouver_valide(entree.validated_data["code"])
    if code is None or code.patient.date_naissance != entree.validated_data["date_naissance"]:
        journaliser(request, EvenementAudit.Action.ACCES_REFUSE, "portail.Inscription", motif="code_invalide")
        raise ValidationError({"detail": MESSAGE_CODE})
    if code.patient.compte_id:
        raise ValidationError({"detail": MESSAGE_CODE})
    # Transaction limitée à la RÉUSSITE : une tentative refusée (ci-dessus) reste au journal,
    # alors qu'une transaction englobant toute la vue l'aurait annulée avec l'erreur.
    with transaction.atomic():
        code.utilise_le = timezone.now()
        code.save(update_fields=["utilise_le", "modifie_le"])
        relier(request, code.patient, mode="code_activation")
    return Response({"detail": "Votre compte est relié à votre dossier.", "patient": str(code.patient.pk)})


activer_avec_code.cls.throttle_scope = "activation"


class NouveauDossierSerializer(PatientSerializer):
    class Meta(PatientSerializer.Meta):
        fields = ["nom", "prenom", "date_naissance", "sexe", "nam", "telephone"]


@api_view(["POST"])
@permission_classes([EstAuthentifie])
@throttle_classes([LimiteActivation])
def creer_dossier(request):
    verifier_admissible(request.user)
    entree = NouveauDossierSerializer(data=request.data)
    entree.is_valid(raise_exception=True)
    if Patient.objects.filter(nam_empreinte=empreinte(entree.validated_data["nam"])).exists():
        journaliser(request, EvenementAudit.Action.ACCES_REFUSE, "portail.Inscription", motif="nam_existant")
        raise ValidationError({"detail": MESSAGE_NAM, "code": "dossier_existant"})
    with transaction.atomic():
        patient = Patient(cree_par=request.user, courriel=request.user.email, **entree.validated_data)
        patient.save()
        relier(request, patient, mode="nouveau_dossier")
    return Response({"detail": "Votre dossier est créé.", "patient": str(patient.pk)}, status=201)


creer_dossier.cls.throttle_scope = "activation"
