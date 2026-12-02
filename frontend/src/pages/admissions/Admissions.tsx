import {
  Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { envoyer, ErreurApi, lire, Page } from "../../api/client";
import { Admission, Lit, PatientResume } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { Chargement, dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";
import RecherchePatient from "../../composants/RecherchePatient";

function ChoixLit({ valeur, surChoix }: { valeur: string; surChoix: (v: string) => void }) {
  const { t } = useTranslation();
  const lits = useQuery({ queryKey: ["lits", ""], queryFn: () => lire<Lit[]>("/lits/") });
  const libres = (lits.data ?? []).filter((l) => l.en_service && !l.occupe);
  return (
    <TextField select label={t("admissions.lit")} value={valeur} onChange={(e) => surChoix(e.target.value)} required>
      {libres.map((l) => <MenuItem key={l.id} value={String(l.id)}>{l.service.nom} · {l.numero}</MenuItem>)}
    </TextField>
  );
}

export default function Admissions() {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const admissions = useQuery({ queryKey: ["admissions"], queryFn: () => lire<Page<Admission>>("/admissions/"),
                                refetchInterval: 30_000 });
  const [dialogue, setDialogue] = useState<null | { type: "admettre" } | { type: "transferer"; adm: Admission }>(null);
  const [patient, setPatient] = useState<PatientResume | null>(null);
  const [motif, setMotif] = useState("");
  const [lit, setLit] = useState("");
  const [erreur, setErreur] = useState<unknown>(null);

  const rafraichir = () => {
    void qc.invalidateQueries({ queryKey: ["admissions"] });
    void qc.invalidateQueries({ queryKey: ["lits"] });
  };
  const fermer = () => { setDialogue(null); setPatient(null); setMotif(""); setLit(""); setErreur(null); };

  const action = useMutation({
    mutationFn: async () => {
      if (dialogue?.type === "admettre") {
        return envoyer("/admissions/", { patient: patient?.id, motif, lit: Number(lit) });
      }
      if (dialogue?.type === "transferer") {
        return envoyer(`/admissions/${dialogue.adm.id}/transferer/`, { lit: Number(lit), motif });
      }
    },
    onSuccess: () => { notifier(t("commun.enregistre")); fermer(); rafraichir(); },
    // 409 : le lit vient d'être pris par quelqu'un d'autre -> on rafraîchit la liste des lits.
    onError: (e) => { setErreur(e); if (e instanceof ErreurApi && e.statut === 409) rafraichir(); },
  });
  const conge = useMutation({
    mutationFn: (a: Admission) => envoyer(`/admissions/${a.id}/conge/`),
    onSuccess: () => { notifier(t("admissions.congeDonne")); rafraichir(); },
    onError: (e) => notifier((e as Error).message, "error"),
  });

  return (
    <>
      <Titre action={peut("admissions.gerer") && (
        <Button variant="contained" onClick={() => setDialogue({ type: "admettre" })}>{t("admissions.admettre")}</Button>
      )}>{t("admissions.titre")}</Titre>
      <ErreurAlerte erreur={admissions.error} />
      {admissions.isLoading ? <Chargement /> : (
        <TableauDonnees legende={t("admissions.titre")} lignes={admissions.data?.results ?? []} cle={(a) => a.id}
          colonnes={[
            { titre: t("patients.patient"), rendu: (a) => peut("notes.lire")
              ? <RouterLink to={`/patients/${a.patient.id}`}>{a.patient.nom.toUpperCase()}, {a.patient.prenom}</RouterLink>
              : `${a.patient.nom.toUpperCase()}, ${a.patient.prenom}` },
            { titre: t("admissions.motif"), rendu: (a) => a.motif },
            { titre: t("admissions.arrivee"), rendu: (a) => dateHeure(a.arrivee_le) },
            { titre: t("admissions.lit"), rendu: (a) => a.lit_actuel?.libelle ?? t("admissions.enAttente") },
            { titre: t("commun.actions"), rendu: (a) => (
              <Stack direction="row" spacing={1}>
                {peut("admissions.gerer") && (
                  <Button size="small" onClick={() => setDialogue({ type: "transferer", adm: a })}>
                    {a.lit_actuel ? t("admissions.transferer") : t("admissions.attribuerLit")}
                  </Button>
                )}
                {peut("admissions.conge") && (
                  <Button size="small" color="warning" onClick={() => {
                    if (window.confirm(t("admissions.confirmerConge", { nom: a.patient.nom }))) conge.mutate(a);
                  }}>{t("admissions.conge")}</Button>
                )}
              </Stack>
            ) },
          ]} />
      )}

      <Dialog open={!!dialogue} onClose={fermer} fullWidth maxWidth="sm">
        <DialogTitle>{dialogue?.type === "admettre" ? t("admissions.admettre") : t("admissions.transferer")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <ErreurAlerte erreur={erreur} />
            {dialogue?.type === "admettre" && <RecherchePatient valeur={patient} surChoix={setPatient} />}
            <TextField label={dialogue?.type === "admettre" ? t("admissions.motif") : t("admissions.motifTransfert")}
                       value={motif} onChange={(e) => setMotif(e.target.value)} required={dialogue?.type === "admettre"} />
            <ChoixLit valeur={lit} surChoix={setLit} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={fermer}>{t("commun.annuler")}</Button>
          <Button variant="contained" onClick={() => action.mutate()} disabled={action.isPending || !lit ||
            (dialogue?.type === "admettre" && (!patient || !motif))}>{t("commun.confirmer")}</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
