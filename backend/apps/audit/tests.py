from django.core.exceptions import PermissionDenied
from django.test import TestCase

from apps.audit.models import EvenementAudit
from apps.commun import fabriques as f


class JournalAjoutSeulementTests(TestCase):
    """Section 5.2 : le journal d'audit ne peut être ni modifié ni supprimé par l'application."""

    def setUp(self):
        self.evt = EvenementAudit.objects.create(
            utilisateur=f.utilisateur(), action="consultation", ressource_type="dme.NoteClinique",
        )

    def test_modification_interdite(self):
        self.evt.action = "creation"
        with self.assertRaises(PermissionDenied):
            self.evt.save()

    def test_suppression_interdite(self):
        with self.assertRaises(PermissionDenied):
            self.evt.delete()

    def test_suppression_en_masse_interdite(self):
        with self.assertRaises(PermissionDenied):
            EvenementAudit.objects.all().delete()

    def test_modification_en_masse_interdite(self):
        with self.assertRaises(PermissionDenied):
            EvenementAudit.objects.update(action="creation")
