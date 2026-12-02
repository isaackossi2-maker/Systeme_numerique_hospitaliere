from django.db import transaction
from django.db.models import Q
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import EvenementAudit
from apps.commun.chiffrement import empreinte
from apps.commun.exceptions import Conflit
from apps.commun.journal import historiser, instantane, journaliser
from apps.commun.lien_soins import filtre_patients_accessibles, raison_acces
from apps.comptes.models import ROLES_CLINIQUES
from apps.patients.models import CodeActivation, Patient
from apps.patients.serializers import PatientRechercheSerializer, PatientSerializer


class PatientVue(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                 mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """
    Identité des patients.
      - Recherche : ?q=<nom ou prénom>  ou  ?nam=<NAM exact> (via l'empreinte)
      - ?mes_patients=1 : uniquement les patients liés au clinicien connecté
    """

    http_method_names = ["get", "post", "patch", "head", "options"]
    permissions_par_action = {
        "list": "patients.lire",
        "retrieve": "patients.lire",
        "create": "patients.ecrire",
        "partial_update": "patients.ecrire",
        "acces": "patients.lire",
        "code_activation": "patients.activation_portail",
    }

    def get_serializer_class(self):
        return PatientRechercheSerializer if self.action == "list" else PatientSerializer

    def get_queryset(self):
        qs = Patient.objects.all()
        p = self.request.query_params
        if self.action == "list":
            if p.get("mes_patients") == "1":
                qs = qs.filter(filtre_patients_accessibles(self.request.user)).distinct()
            elif not (q := p.get("q", "").strip()) and not p.get("nam"):
                # Pas de liste complète de tous les patients : on exige un critère
                # (minimisation, et freine le moissonnage de données).
                return qs.none()
            if q := p.get("q", "").strip():
                # Chaque mot doit apparaître dans le nom OU le prénom.
                for mot in q.split()[:3]:
                    qs = qs.filter(Q(nom__icontains=mot) | Q(prenom__icontains=mot))
            if nam := p.get("nam"):
                # On ne peut pas chercher dans un champ chiffré : on cherche l'empreinte.
                qs = qs.filter(nam_empreinte=empreinte(nam))
        return qs.order_by("nom", "prenom")

    def retrieve(self, request, *args, **kwargs):
        reponse = super().retrieve(request, *args, **kwargs)
        journaliser(request, EvenementAudit.Action.CONSULTATION, "patients.Patient", kwargs["pk"], kwargs["pk"])
        return reponse

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        # Détection des doublons (section 3.2) : même NAM => refus ; même nom +
        # date de naissance => avertissement, l'agent doit confirmer.
        if Patient.objects.filter(nam_empreinte=empreinte(d["nam"])).exists():
            raise Conflit("Un patient avec ce numéro d'assurance maladie existe déjà.")
        semblables = Patient.objects.filter(
            nom__iexact=d["nom"], prenom__iexact=d["prenom"], date_naissance=d["date_naissance"])
        if semblables.exists() and not d.get("confirmer_doublon"):
            return Response(
                {"detail": "Doublon possible : vérifiez s'il s'agit de la même personne.",
                 "code": "doublon_possible",
                 "candidats": PatientRechercheSerializer(semblables, many=True).data},
                status=status.HTTP_409_CONFLICT,
            )
        d.pop("confirmer_doublon", None)
        patient = serializer.save(cree_par=request.user)
        journaliser(request, EvenementAudit.Action.CREATION, "patients.Patient", patient.pk, patient.pk)
        return Response(PatientSerializer(patient).data, status=status.HTTP_201_CREATED)

    @transaction.atomic
    def perform_update(self, serializer):
        serializer.validated_data.pop("confirmer_doublon", None)
        avant = instantane(serializer.instance)
        patient = serializer.save()
        apres = instantane(patient)
        champs = historiser(self.request.user, patient, avant, apres)
        journaliser(self.request, EvenementAudit.Action.MODIFICATION, "patients.Patient", patient.pk, patient.pk,
                    champs=sorted(champs))

    @action(detail=True, methods=["post"], url_path="code-activation")
    def code_activation(self, request, pk=None):
        """
        Génère un code d'activation du portail pour ce patient (à lui remettre en personne).
        Le code n'est affiché QU'UNE fois : la base n'en garde que l'empreinte.
        """
        patient = self.get_object()
        if patient.compte_id:
            raise Conflit("Ce patient a déjà un compte relié au portail.")
        objet, clair = CodeActivation.generer(request.user, patient)
        journaliser(request, EvenementAudit.Action.CREATION, "patients.CodeActivation", objet.pk, patient.pk)
        return Response({"code": clair, "expire_le": objet.expire_le}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def acces(self, request, pk=None):
        """Le clinicien a-t-il accès au dossier ? Sert au front pour proposer le bris de verre."""
        patient = self.get_object()
        if not (request.user.roles & ROLES_CLINIQUES):
            return Response({"acces": False, "raison": None})
        raison = raison_acces(request.user, patient)
        return Response({"acces": raison is not None, "raison": raison})
