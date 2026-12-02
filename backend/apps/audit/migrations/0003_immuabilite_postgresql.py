"""
Dernière ligne de défense : l'immuabilité imposée PAR POSTGRESQL.

Les méthodes save()/delete() de Django protègent contre les erreurs du code
de l'application. Mais un script SQL, une console d'administration ou une
injection SQL passeraient à côté. Ces déclencheurs (triggers) refusent
l'opération au niveau de la base elle-même, quel que soit le client.

- Journal d'audit, historique, consentements, mouvements de stock :
  ni UPDATE ni DELETE, jamais.
- Notes cliniques : une note SIGNÉE ne peut être ni modifiée ni supprimée.
"""
from django.db import migrations

TABLES_AJOUT_SEULEMENT = [
    "audit_evenementaudit",
    "audit_historique",
    "portail_consentementevenement",
    "stocks_mouvementstock",
]

SQL_FONCTION = """
CREATE OR REPLACE FUNCTION refuser_modification() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Table % en ajout seulement : % interdit.', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION proteger_note_signee() RETURNS trigger AS $$
BEGIN
    IF OLD.statut = 'signee' THEN
        RAISE EXCEPTION 'Note clinique signée : % interdit. Ajoutez un addenda.', TG_OP
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
"""

SQL_DECLENCHEURS = "\n".join(
    f"CREATE TRIGGER {t}_ajout_seulement BEFORE UPDATE OR DELETE ON {t} "
    f"FOR EACH ROW EXECUTE FUNCTION refuser_modification();"
    for t in TABLES_AJOUT_SEULEMENT
) + """
CREATE TRIGGER dme_note_signee_immuable BEFORE UPDATE OR DELETE ON dme_noteclinique
    FOR EACH ROW EXECUTE FUNCTION proteger_note_signee();
"""

SQL_RETOUR = "\n".join(f"DROP TRIGGER IF EXISTS {t}_ajout_seulement ON {t};" for t in TABLES_AJOUT_SEULEMENT) + """
DROP TRIGGER IF EXISTS dme_note_signee_immuable ON dme_noteclinique;
DROP FUNCTION IF EXISTS refuser_modification();
DROP FUNCTION IF EXISTS proteger_note_signee();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0002_initial"),
        ("dme", "0001_initial"),
        ("portail", "0001_initial"),
        ("stocks", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(SQL_FONCTION + SQL_DECLENCHEURS, reverse_sql=SQL_RETOUR),
    ]
