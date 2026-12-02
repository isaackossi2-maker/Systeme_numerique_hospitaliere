import { Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, Stack, TextField } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire, modifier, Page } from "../../api/client";
import { date, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Incident { id: string; detecte_le: string; description: string; renseignements_vises: string; nb_personnes_visees: number;
                     risque_prejudice_serieux: boolean; mesures_prises: string; cai_avisee_le: string | null;
                     personnes_avisees_le: string | null; clos_le: string | null }

/** Registre des incidents de confidentialité (Loi 25). */
export default function Incidents() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const incidents = useQuery({ queryKey: ["incidents"], queryFn: () => lire<Page<Incident>>("/conformite/incidents/") });
  const [nouveau, setNouveau] = useState<Partial<Incident> | null>(null);
  const maintenant = () => new Date().toISOString();
  const rafraichir = () => qc.invalidateQueries({ queryKey: ["incidents"] });
  const creer = useMutation({
    mutationFn: (i: Partial<Incident>) => envoyer("/conformite/incidents/", { ...i, detecte_le: i.detecte_le || maintenant() }),
    onSuccess: () => { notifier(t("commun.enregistre")); setNouveau(null); void rafraichir(); },
  });
  const maj = useMutation({
    mutationFn: ({ id, champ }: { id: string; champ: string }) => modifier(`/conformite/incidents/${id}/`, { [champ]: maintenant() }),
    onSuccess: () => { void rafraichir(); }, onError: (e) => notifier((e as Error).message, "error"),
  });
  return (
    <>
      <Titre action={<Button variant="contained" onClick={() => setNouveau({ risque_prejudice_serieux: false, nb_personnes_visees: 1 })}>
        {t("incidents.declarer")}</Button>}>{t("incidents.titre")}</Titre>
      <ErreurAlerte erreur={incidents.error} />
      <TableauDonnees legende={t("incidents.titre")} lignes={incidents.data?.results ?? []} cle={(i) => i.id} colonnes={[
        { titre: t("incidents.detecte"), rendu: (i) => date(i.detecte_le) },
        { titre: t("champs.description"), rendu: (i) => i.description },
        { titre: t("incidents.personnes"), rendu: (i) => i.nb_personnes_visees },
        { titre: t("incidents.risque"), rendu: (i) => i.risque_prejudice_serieux
          ? <Chip size="small" color="error" label={t("incidents.serieux")} /> : t("commun.non") },
        { titre: t("incidents.avis"), rendu: (i) => i.risque_prejudice_serieux ? (
          <Stack spacing={0.5}>
            {i.cai_avisee_le ? `CAI : ${date(i.cai_avisee_le)}` : <Button size="small" onClick={() => maj.mutate({ id: i.id, champ: "cai_avisee_le" })}>{t("incidents.aviserCai")}</Button>}
            {i.personnes_avisees_le ? `${t("incidents.personnes")} : ${date(i.personnes_avisees_le)}` :
              <Button size="small" onClick={() => maj.mutate({ id: i.id, champ: "personnes_avisees_le" })}>{t("incidents.aviserPersonnes")}</Button>}
          </Stack>) : "—" },
        { titre: t("champs.statut"), rendu: (i) => i.clos_le ? t("incidents.clos") :
          <Button size="small" onClick={() => maj.mutate({ id: i.id, champ: "clos_le" })}>{t("incidents.clore")}</Button> },
      ]} />
      {nouveau && (
        <Dialog open onClose={() => setNouveau(null)} fullWidth maxWidth="sm">
          <DialogTitle>{t("incidents.declarer")}</DialogTitle>
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <ErreurAlerte erreur={creer.error} />
              <TextField label={t("champs.description")} multiline minRows={2} required value={nouveau.description ?? ""}
                         onChange={(e) => setNouveau({ ...nouveau, description: e.target.value })} />
              <TextField label={t("incidents.renseignements")} required value={nouveau.renseignements_vises ?? ""}
                         onChange={(e) => setNouveau({ ...nouveau, renseignements_vises: e.target.value })} />
              <TextField type="number" label={t("incidents.personnes")} value={nouveau.nb_personnes_visees}
                         onChange={(e) => setNouveau({ ...nouveau, nb_personnes_visees: Number(e.target.value) })} />
              <FormControlLabel control={<Checkbox checked={!!nouveau.risque_prejudice_serieux}
                onChange={(e) => setNouveau({ ...nouveau, risque_prejudice_serieux: e.target.checked })} />} label={t("incidents.risqueSerieux")} />
              <TextField label={t("incidents.mesures")} multiline value={nouveau.mesures_prises ?? ""}
                         onChange={(e) => setNouveau({ ...nouveau, mesures_prises: e.target.value })} />
            </Stack>
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setNouveau(null)}>{t("commun.annuler")}</Button>
            <Button variant="contained" onClick={() => creer.mutate(nouveau)}>{t("commun.enregistrer")}</Button>
          </DialogActions>
        </Dialog>
      )}
    </>
  );
}
