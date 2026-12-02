"""
Logique métier du DME : alertes d'allergie, signature, addenda, administration.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException

from apps.dme.models import AdministrationMedicament, Allergie, NoteClinique, Prescription


class ConflitAllergie(APIException):
    """409 : la prescription entre en conflit avec une allergie connue (section 3.3)."""

    status_code = status.HTTP_409_CONFLICT
    default_code = "conflit_allergie"

    def __init__(self, conflits):
        super().__init__({
            "detail": "Attention : ce médicament entre en conflit avec une allergie connue du patient.",
            "code": "conflit_allergie",
            "allergies": conflits,
        })


def allergies_en_conflit(patient, medicament) -> list[dict]:
    """
    Conflit si une allergie ACTIVE porte sur un principe actif du médicament,
    ou sur un principe de la même classe (allergie croisée, ex. pénicillines).
    """
    principes = list(medicament.principes_actifs.all())
    classes = {p.classe for p in principes if p.classe}
    allergies = Allergie.objects.filter(patient=patient, statut=Allergie.Statut.ACTIVE).filter(
        Q(principe_actif__in=principes) | Q(principe_actif__classe__in=classes)
    ).select_related("principe_actif")
    return [
        {"id": str(a.id), "substance": a.principe_actif.nom, "classe": a.principe_actif.classe,
         "severite": a.severite, "reaction": a.reaction}
        for a in allergies
    ]


def verifier_prescription(patient, medicament, derogation: bool, justification: str):
    conflits = allergies_en_conflit(patient, medicament)
    if conflits and not (derogation and justification.strip()):
        # Le front affiche l'alerte ; le médecin peut confirmer EN JUSTIFIANT.
        raise ConflitAllergie(conflits)
    return conflits


@transaction.atomic
def signer_note(auteur, note: NoteClinique) -> NoteClinique:
    note = NoteClinique.objects.select_for_update().get(pk=note.pk)
    if note.statut == NoteClinique.Statut.SIGNEE:
        raise ValidationError("Cette note est déjà signée.")
    if note.cree_par_id != auteur.pk:
        raise ValidationError("Seul l'auteur d'une note peut la signer.")
    note.statut = NoteClinique.Statut.SIGNEE
    note.signee_le = timezone.now()
    note.signee_par = auteur
    note.save()
    return note


def creer_addenda(auteur, note: NoteClinique, contenu: str, signer: bool = True) -> NoteClinique:
    if note.statut != NoteClinique.Statut.SIGNEE:
        raise ValidationError("Une note en brouillon se modifie directement ; l'addenda sert aux notes signées.")
    maintenant = timezone.now()
    return NoteClinique.objects.create(
        cree_par=auteur, patient=note.patient, admission=note.admission, type=NoteClinique.Type.ADDENDA,
        contenu=contenu, note_parente=note,
        statut=NoteClinique.Statut.SIGNEE if signer else NoteClinique.Statut.BROUILLON,
        signee_le=maintenant if signer else None, signee_par=auteur if signer else None,
    )


@transaction.atomic
def administrer(auteur, prescription: Prescription, quantite: int, statut: str,
                remarque="") -> AdministrationMedicament:
    """
    Critère d'acceptation 3.5 : administrer un médicament prescrit DIMINUE
    le stock et déclenche une alerte si le seuil est franchi. Tout se passe
    dans UNE transaction : si le stock est insuffisant, l'administration
    n'est pas enregistrée non plus.
    """
    from apps.stocks.services import sortir_pour_administration

    if prescription.statut != Prescription.Statut.ACTIVE:
        raise ValidationError("Cette prescription n'est pas active.")
    administration = AdministrationMedicament.objects.create(
        cree_par=auteur, prescription=prescription, administree_le=timezone.now(),
        quantite=quantite, statut=statut, remarque=remarque,
    )
    if statut == AdministrationMedicament.Statut.DONNEE:
        sortir_pour_administration(auteur, administration)
    return administration
