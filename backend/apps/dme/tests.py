from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.commun import fabriques as f
from apps.dme.models import NoteClinique


class NoteSigneeTests(TestCase):
    """Section 3.3 : une note signée n'est jamais effacée, seulement corrigée par un addenda."""

    def setUp(self):
        self.medecin = f.utilisateur("medecin")
        self.patient = f.patient(self.medecin)
        self.note = NoteClinique.objects.create(
            cree_par=self.medecin, patient=self.patient, type="evolution", contenu="Patient stable.",
            statut="signee", signee_le=timezone.now(), signee_par=self.medecin,
        )

    def test_une_note_signee_ne_peut_pas_etre_modifiee(self):
        self.note.contenu = "Texte réécrit"
        with self.assertRaises(ValidationError):
            self.note.save()

    def test_une_note_signee_ne_peut_pas_etre_supprimee(self):
        with self.assertRaises(ValidationError):
            self.note.delete()

    def test_on_corrige_par_un_addenda(self):
        addenda = NoteClinique.objects.create(
            cree_par=self.medecin, patient=self.patient, type="addenda",
            contenu="Correction : TA 130/85 et non 150/85.", note_parente=self.note,
        )
        self.assertEqual(list(self.note.addenda.all()), [addenda])

    def test_un_addenda_sans_note_parente_est_refuse_par_la_base(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            NoteClinique.objects.create(cree_par=self.medecin, patient=self.patient, type="addenda", contenu="?")

    def test_une_note_signee_sans_signataire_est_refusee_par_la_base(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            NoteClinique.objects.create(
                cree_par=self.medecin, patient=self.patient, type="evolution", contenu="...", statut="signee",
            )
