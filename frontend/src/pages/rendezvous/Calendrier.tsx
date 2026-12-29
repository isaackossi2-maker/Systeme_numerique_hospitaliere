import {
  Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Paper, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router-dom";

import { api, envoyer, lire, Page } from "../../api/client";
import { PatientResume, RendezVous } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";
import PriseRendezVous from "../../composants/PriseRendezVous";
import RecherchePatient from "../../composants/RecherchePatient";

interface Plage { id: number; debut: string; fin: string; duree_rdv_minutes: number; virtuel_permis: boolean }

function Plages() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [debut, setDebut] = useState("");
  const [heures, setHeures] = useState("3");
  const plages = useQuery({ queryKey: ["plages"], queryFn: () => lire<Page<Plage>>("/plages/") });
  const creer = useMutation({
    mutationFn: () => {
      const d = new Date(debut);
      return envoyer("/plages/", { debut: d.toISOString(), fin: new Date(d.getTime() + Number(heures) * 3_600_000).toISOString(),
                                   duree_rdv_minutes: 30, virtuel_permis: true });
    },
    onSuccess: () => { setDebut(""); void qc.invalidateQueries({ queryKey: ["plages"] }); },
  });
  const supprimer = useMutation({
    mutationFn: (id: number) => api(`/plages/${id}/`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["plages"] }),
  });
  return (
    <Paper variant="outlined" sx={{ p: 2, mt: 3 }}>
      <Typography variant="h6" component="h2" gutterBottom>{t("rdv.mesDisponibilites")}</Typography>
      <ErreurAlerte erreur={creer.error ?? supprimer.error} />
      <Stack direction={{ xs: "column", sm: "row" }} spacing={1} sx={{ mb: 2 }}>
        <TextField type="datetime-local" label={t("rdv.debutPlage")} value={debut} onChange={(e) => setDebut(e.target.value)}
                   slotProps={{ inputLabel: { shrink: true } }} size="small" />
        <TextField type="number" label={t("rdv.dureeHeures")} value={heures} onChange={(e) => setHeures(e.target.value)}
                   size="small" slotProps={{ htmlInput: { min: 1, max: 12 } }} sx={{ width: 140 }} />
        <Button variant="outlined" disabled={!debut} onClick={() => creer.mutate()}>{t("commun.ajouter")}</Button>
      </Stack>
      <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
        {plages.data?.results.map((p) => (
          <Chip key={p.id} label={`${dateHeure(p.debut)} → ${new Date(p.fin).toLocaleTimeString("fr-CA", { hour: "2-digit", minute: "2-digit" })}`}
                onDelete={() => supprimer.mutate(p.id)} />
        ))}
      </Stack>
    </Paper>
  );
}

export default function Calendrier() {
  const { t } = useTranslation();
  const { peut, moi } = useMoi();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const estMedecin = !!moi?.roles.includes("medecin");
  const [jour, setJour] = useState(new Date().toISOString().slice(0, 10));
  const [nouveau, setNouveau] = useState(false);
  const [patient, setPatient] = useState<PatientResume | null>(null);
  const cle = ["rendezvous", jour];
  const rdv = useQuery({ queryKey: cle, queryFn: () => lire<Page<RendezVous>>(`/rendezvous/?date=${jour}`) });
  const action = useMutation({
    mutationFn: ({ r, op }: { r: RendezVous; op: "annuler" | "terminer" }) => envoyer(`/rendezvous/${r.id}/${op}/`),
    onSuccess: () => { notifier(t("commun.enregistre")); void qc.invalidateQueries({ queryKey: ["rendezvous"] }); },
    onError: (e) => notifier((e as Error).message, "error"),
  });

  return (
    <>
      <Titre action={
        <Stack direction="row" spacing={1}>
          <TextField type="date" size="small" label={t("rdv.jour")} value={jour} onChange={(e) => setJour(e.target.value)}
                     slotProps={{ inputLabel: { shrink: true } }} />
          {peut("rendezvous.gerer") && <Button variant="contained" onClick={() => setNouveau(true)}>{t("rdv.nouveau")}</Button>}
        </Stack>
      }>{estMedecin ? t("rdv.monCalendrier") : t("rdv.titre")}</Titre>
      <ErreurAlerte erreur={rdv.error} />
      <TableauDonnees legende={t("rdv.titre")} lignes={rdv.data?.results ?? []} cle={(r) => r.id} colonnes={[
        { titre: t("rdv.heure"), rendu: (r) => new Date(r.debut).toLocaleTimeString("fr-CA", { hour: "2-digit", minute: "2-digit" }) },
        { titre: t("patients.patient"), rendu: (r) => (peut("notes.lire")
          ? <RouterLink to={`/patients/${r.patient}`}>{r.patient_nom}</RouterLink> : r.patient_nom) },
        { titre: t("rdv.medecin"), rendu: (r) => r.medecin_nom },
        { titre: t("rdv.type"), rendu: (r) => t(`rdv.types.${r.type}`) },
        { titre: t("champs.statut"), rendu: (r) => <Chip size="small" label={t(`rdv.statuts.${r.statut}`)} /> },
        { titre: t("commun.actions"), rendu: (r) => r.statut === "planifie" && (
          <Stack direction="row" spacing={1}>
            {r.teleconsultation && estMedecin && <Button size="small" component={RouterLink} to={r.teleconsultation}>{t("rdv.rejoindre")}</Button>}
            {estMedecin && <Button size="small" onClick={() => action.mutate({ r, op: "terminer" })}>{t("rdv.terminer")}</Button>}
            <Button size="small" color="warning" onClick={() => action.mutate({ r, op: "annuler" })}>{t("commun.annuler")}</Button>
          </Stack>
        ) },
      ]} />
      {estMedecin && <Plages />}
      <Dialog open={nouveau} onClose={() => setNouveau(false)} fullWidth maxWidth="sm">
        <DialogTitle>{t("rdv.nouveau")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <RecherchePatient valeur={patient} surChoix={setPatient} />
            {patient && (
              <PriseRendezVous urlCreation="/rendezvous/" extra={{ patient: patient.id }} surSucces={() => {
                notifier(t("rdv.reserve")); setNouveau(false); setPatient(null);
                void qc.invalidateQueries({ queryKey: ["rendezvous"] });
              }} />
            )}
          </Stack>
        </DialogContent>
        <DialogActions><Button onClick={() => setNouveau(false)}>{t("commun.fermer")}</Button></DialogActions>
      </Dialog>
    </>
  );
}
