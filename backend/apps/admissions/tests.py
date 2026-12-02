from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from apps.admissions.models import Admission, AffectationLit
from apps.commun import fabriques as f


class AttributionLitTests(TestCase):
    """Critère d'acceptation 3.2 : un lit n'est jamais attribué à deux patients."""

    def setUp(self):
        self.agent = f.utilisateur("agent")
        self.lit = f.lit()
        self.adm_a = f.admission(self.agent, f.patient(self.agent, "Tremblay", "FICT0001"))
        self.adm_b = f.admission(self.agent, f.patient(self.agent, "Gagnon", "FICT0002"))

    def affecter(self, adm, lit):
        return AffectationLit.objects.create(cree_par=self.agent, admission=adm, lit=lit, debut=timezone.now())

    def test_la_base_refuse_un_deuxieme_patient_dans_le_meme_lit(self):
        self.affecter(self.adm_a, self.lit)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.affecter(self.adm_b, self.lit)

    def test_le_lit_redevient_disponible_apres_la_fin_de_l_affectation(self):
        aff = self.affecter(self.adm_a, self.lit)
        aff.fin = timezone.now()
        aff.save()
        self.affecter(self.adm_b, self.lit)   # ne doit PAS lever d'erreur

    def test_un_patient_ne_peut_avoir_deux_admissions_en_cours(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Admission.objects.create(
                cree_par=self.agent, patient=self.adm_a.patient, motif="Doublon", arrivee_le=timezone.now(),
            )
