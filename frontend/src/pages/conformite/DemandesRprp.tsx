import { Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { lire, modifier, Page } from "../../api/client";
import { date, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Demande { id: string; type: string; type_libelle: string; description: string; statut: string; cree_le: string;
                    echeance: string; jours_restants: number; en_retard: boolean; reponse: string; patient_nom: string }

/** Le RPRP traite les demandes Loi 25 et suit le délai légal de 30 jours. */
export default function DemandesRprp() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const demandes = useQuery({ queryKey: ["demandes-rprp"], queryFn: () => lire<Page<Demande>>("/conformite/demandes/") });
  const [edition, setEdition] = useState<Demande | null>(null);
  const enregistrer = useMutation({
    mutationFn: (d: Demande) => modifier(`/conformite/demandes/${d.id}/`, { statut: d.statut, reponse: d.reponse }),
    onSuccess: () => { notifier(t("commun.enregistre")); setEdition(null); void qc.invalidateQueries({ queryKey: ["demandes-rprp"] }); },
  });
  return (
    <>
      <Titre>{t("demandes.titreRprp")}</Titre>
      <ErreurAlerte erreur={demandes.error} />
      <TableauDonnees legende={t("demandes.titreRprp")} lignes={demandes.data?.results ?? []} cle={(d) => d.id} colonnes={[
        { titre: t("patients.patient"), rendu: (d) => d.patient_nom },
        { titre: t("champs.type"), rendu: (d) => d.type_libelle },
        { titre: t("demandes.recue"), rendu: (d) => date(d.cree_le) },
        { titre: t("demandes.echeance"), rendu: (d) => (
          <Chip size="small" color={d.en_retard ? "error" : d.jours_restants <= 5 ? "warning" : "default"}
                label={["completee", "refusee"].includes(d.statut) ? date(d.echeance)
                  : d.en_retard ? t("demandes.enRetard") : t("demandes.joursRestants", { n: d.jours_restants })} />
        ) },
        { titre: t("champs.statut"), rendu: (d) => t(`demandes.statuts.${d.statut}`) },
        { titre: t("commun.actions"), rendu: (d) => <Button size="small" onClick={() => setEdition({ ...d })}>{t("demandes.traiter")}</Button> },
      ]} />
      {edition && (
        <Dialog open onClose={() => setEdition(null)} fullWidth maxWidth="sm">
          <DialogTitle>{edition.type_libelle} — {edition.patient_nom}</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <ErreurAlerte erreur={enregistrer.error} />
              <TextField label={t("champs.description")} value={edition.description} multiline slotProps={{ input: { readOnly: true } }} />
              <TextField select label={t("champs.statut")} value={edition.statut} onChange={(e) => setEdition({ ...edition, statut: e.target.value })}>
                {["recue", "en_traitement", "completee", "refusee"].map((s) => <MenuItem key={s} value={s}>{t(`demandes.statuts.${s}`)}</MenuItem>)}
              </TextField>
              <TextField label={t("demandes.reponse")} value={edition.reponse} multiline minRows={3}
                         onChange={(e) => setEdition({ ...edition, reponse: e.target.value })}
                         helperText={edition.statut === "refusee" ? t("demandes.refusMotive") : undefined} />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setEdition(null)}>{t("commun.annuler")}</Button>
            <Button variant="contained" onClick={() => enregistrer.mutate(edition)}>{t("commun.enregistrer")}</Button>
          </DialogActions>
        </Dialog>
      )}
    </>
  );
}
