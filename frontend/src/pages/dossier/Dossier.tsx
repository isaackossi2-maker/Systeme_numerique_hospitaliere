import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { Alert, AlertTitle, Box, Button, Chip, Paper, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { envoyer, lire } from "../../api/client";
import { useMoi } from "../../auth/moi";
import { Chargement, date, ErreurAlerte } from "../../composants/commun";
import Notes from "./Notes";
import Prescriptions from "./Prescriptions";
import { Allergies, Antecedents, Consentements, Diagnostics, Resultats, SignesVitaux, Soins } from "./Sections";

interface Identite { id: string; nom: string; prenom: string; date_naissance: string; sexe: string; nam_masque: string }

/**
 * Accès d'urgence (« bris de verre », section 5.2). Affiché quand le clinicien n'a
 * aucun lien de soins : il doit JUSTIFIER, l'accès expire, et tout est tracé et révisé.
 */
function BrisDeVerre({ patientId, surAcces }: { patientId: string; surAcces: () => void }) {
  const { t } = useTranslation();
  const [justification, setJustification] = useState("");
  const declencher = useMutation({
    mutationFn: () => envoyer("/bris-de-verre/", { patient: patientId, justification }),
    onSuccess: surAcces,
  });
  return (
    <Alert severity="warning" icon={<WarningAmberIcon />} sx={{ maxWidth: 720 }}>
      <AlertTitle>{t("dossier.aucunLien")}</AlertTitle>
      <Typography variant="body2" sx={{ mb: 2 }}>{t("dossier.brisExplication")}</Typography>
      <ErreurAlerte erreur={declencher.error} />
      <TextField label={t("dossier.justification")} value={justification} onChange={(e) => setJustification(e.target.value)}
                 multiline minRows={3} fullWidth required helperText={t("dossier.justificationAide")} sx={{ mb: 1 }} />
      <Button variant="contained" color="warning" disabled={justification.trim().length < 20 || declencher.isPending}
              onClick={() => declencher.mutate()}>{t("dossier.declencherBris")}</Button>
    </Alert>
  );
}

export default function Dossier() {
  const { id = "" } = useParams();
  const { t } = useTranslation();
  const { peut } = useMoi();
  const qc = useQueryClient();
  const [onglet, setOnglet] = useState("resume");
  const acces = useQuery({ queryKey: ["acces", id], queryFn: () => lire<{ acces: boolean; raison: string | null }>(`/patients/${id}/acces/`) });
  const identite = useQuery({ queryKey: ["patient", id], queryFn: () => lire<Identite>(`/patients/${id}/`) });
  const ok = !!acces.data?.acces;
  const allergies = useQuery({
    queryKey: ["dossier", id, "allergies"],
    queryFn: () => lire<{ results: { id: string; statut: string; principe_actif_nom: string | null; substance_libre: string; severite: string }[] }>(
      `/patients/${id}/allergies/`),
    enabled: ok,
  });

  if (acces.isLoading || identite.isLoading) return <Chargement />;
  const p = identite.data;
  const actives = (allergies.data?.results ?? []).filter((a) => a.statut === "active");

  return (
    <>
      <ErreurAlerte erreur={identite.error ?? acces.error} />
      {p && (
        <Paper variant="outlined" sx={{ p: 2, mb: 2 }}>
          <Typography variant="h5" component="h1">{p.nom.toUpperCase()}, {p.prenom}</Typography>
          <Typography variant="body2" color="text.secondary">
            {t("patients.champs.date_naissance")} : {date(p.date_naissance)} · {t(`patients.sexe.${p.sexe}`)} · NAM {p.nam_masque}
          </Typography>
          {acces.data?.raison === "bris_de_verre" && (
            <Chip color="warning" size="small" sx={{ mt: 1 }} label={t("dossier.accesUrgenceActif")} />
          )}
          {ok && (
            <Box sx={{ mt: 1 }} role="region" aria-label={t("dossier.allergies")}>
              {actives.length === 0
                ? <Chip size="small" label={t("dossier.aucuneAllergie")} />
                : actives.map((a) => (
                  <Chip key={a.id} color="error" size="small" sx={{ mr: 0.5 }}
                        label={`${t("dossier.allergie")} : ${a.principe_actif_nom ?? a.substance_libre} (${t(`dossier.severite.${a.severite}`)})`} />
                ))}
            </Box>
          )}
        </Paper>
      )}

      {!ok && peut("bris_de_verre.declencher") && (
        <BrisDeVerre patientId={id} surAcces={() => { void qc.invalidateQueries({ queryKey: ["acces", id] }); }} />
      )}

      {ok && (
        <>
          <Tabs value={onglet} onChange={(_, v) => setOnglet(v)} variant="scrollable" allowScrollButtonsMobile sx={{ mb: 2 }}>
            <Tab value="resume" label={t("dossier.onglets.resume")} />
            <Tab value="notes" label={t("dossier.onglets.notes")} />
            <Tab value="vitaux" label={t("dossier.onglets.vitaux")} />
            <Tab value="soins" label={t("dossier.onglets.soins")} />
            <Tab value="prescriptions" label={t("dossier.onglets.prescriptions")} />
            <Tab value="resultats" label={t("dossier.onglets.resultats")} />
            <Tab value="consentements" label={t("dossier.onglets.consentements")} />
          </Tabs>
          {onglet === "resume" && (
            <Stack spacing={3}>
              <Allergies patientId={id} />
              <Diagnostics patientId={id} />
              <Antecedents patientId={id} />
            </Stack>
          )}
          {onglet === "notes" && <Notes patientId={id} />}
          {onglet === "vitaux" && <SignesVitaux patientId={id} />}
          {onglet === "soins" && <Soins patientId={id} />}
          {onglet === "prescriptions" && <Prescriptions patientId={id} />}
          {onglet === "resultats" && <Resultats patientId={id} />}
          {onglet === "consentements" && <Consentements patientId={id} />}
        </>
      )}
    </>
  );
}
