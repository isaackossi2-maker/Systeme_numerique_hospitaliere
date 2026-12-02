"""
Celery : tâches en arrière-plan (rappels, alertes, rapports).
C'est l'équivalent Python de BullMQ proposé dans l'énoncé ; Redis sert de file.
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("saint_charles")
app.config_from_object("django.conf:settings", namespace="CELERY")
# Cherche les tâches dans le module « taches.py » de chaque app.
app.autodiscover_tasks(related_name="taches")
