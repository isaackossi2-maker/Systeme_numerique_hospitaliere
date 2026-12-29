import {
  Alert, AlertTitle, Autocomplete, Button, Card, CardContent, Checkbox, Dialog, DialogActions, DialogContent,
  DialogTitle, FormControlLabel, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, ErreurApi, lire } from "../../api/client";
import { Medicament } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { dateHeure, ErreurAlerte, TableauDonnees, useNotifier } from "../../composants/commun";
import { useRessource } from "./outils";

interface Prescription {
  id: string; medicament_libelle: string; dose: string; voie: string; frequence: string; debut: string;
  statut: string; cree_par_nom: string; alerte_allergie_ignoree: boolean;
}
interface Conflit { id: string; substance: string; classe: string; severite: string; reaction: string }

const VIDE = { dose: "", voie: "orale", frequence: "" };

export default function Prescriptions({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const { lignes, invalider } = useRessource<Prescription>(patientId, "prescriptions");
  const medicaments = useQuery({ queryKey: ["medicaments"], queryFn: () => lire<Medicament[]>("/medicaments/"),
                                 enabled: peut("prescriptions.ecrire") });
  const [med, setMed] = useState<Medicament | null>(null);
  const [f, setF] = useState(VIDE);
  const [conflits, setConflits] = useState<Conflit[]>([]);
  const [derogation, setDerogation] = useState(false);
  const [justification, setJustification] = useState("");
  const [administration, setAdministration] = useState<Prescription | null>(null);
  const [quantite, setQuantite] = useState("1");

  // Vérification TÔT : dès que le médecin choisit le médicament, on affiche l'alerte.
  const choisir = async (m: Medicament | null) => {
    setMed(m); setConflits([]); setDerogation(false); setJustification("");
    if (m) {
      const r = await envoyer<{ allergies: Conflit[] }>(`/patients/${patientId}/prescriptions/verifier/`, { medicament: m.id });
      setConflits(r.allergies);
    }
  };

  const prescrire = useMutation({
    mutationFn: () => envoyer(`/patients/${patientId}/prescriptions/`, {
      medicament: med?.id, ...f, debut: new Date().toISOString(),
      alerte_allergie_ignoree: derogation, justification_derogation: justification,
    }),
    onSuccess: () => { notifier(t("prescriptions.creee")); setMed(null); setF(VIDE); setConflits([]); void invalider(); },
    onError: (e) => {
      if (e instanceof ErreurApi && e.code === "conflit_allergie") setConflits(e.donnees.allergies as Conflit[]);
    },
  });

  const administrer = useMutation({
    mutationFn: ({ statut }: { statut: string }) => envoyer(
      `/patients/${patientId}/prescriptions/${administration?.id}/administrer/`, { quantite: Number(quantite), statut }),
    onSuccess: () => {
      notifier(t("prescriptions.administree"));
      setAdministration(null);
      void qc.invalidateQueries({ queryKey: ["stocks"] });
    },
    onError: (e) => notifier((e as Error).message, "error"),
  });

  return (
    <Stack spacing={2}>
      {peut("prescriptions.ecrire") && (
        <Card variant="outlined">
          <CardContent>
            <Stack spacing={1.5}>
              <Typography variant="subtitle1" component="h2">{t("prescriptions.nouvelle")}</Typography>
              <Autocomplete options={medicaments.data ?? []} value={med} onChange={(_, m) => void choisir(m)}
                            getOptionLabel={(m) => m.libelle} isOptionEqualToValue={(a, b) => a.id === b.id}
                            renderInput={(p) => <TextField {...p} label={t("prescriptions.medicament")} required />} />
              {conflits.length > 0 && (
                <Alert severity="error" role="alert">
                  <AlertTitle>{t("prescriptions.alerteAllergie")}</AlertTitle>
                  {conflits.map((c) => (
                    <Typography key={c.id} variant="body2">
                      {c.substance} ({c.classe}) — {t(`dossier.severite.${c.severite}`)} {c.reaction && `· ${c.reaction}`}
                    </Typography>
                  ))}
                  <FormControlLabel sx={{ mt: 1 }} control={<Checkbox checked={derogation} onChange={(e) => setDerogation(e.target.checked)} />}
                                    label={t("prescriptions.passerOutre")} />
                  {derogation && (
                    <TextField fullWidth required multiline label={t("prescriptions.justification")} value={justification}
                               onChange={(e) => setJustification(e.target.value)} sx={{ mt: 1, bgcolor: "background.paper" }} />
                  )}
                </Alert>
              )}
              <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
                <TextField label={t("prescriptions.dose")} value={f.dose} onChange={(e) => setF({ ...f, dose: e.target.value })} required />
                <TextField label={t("prescriptions.voie")} value={f.voie} onChange={(e) => setF({ ...f, voie: e.target.value })} required />
                <TextField label={t("prescriptions.frequence")} value={f.frequence} placeholder="q6h"
                           onChange={(e) => setF({ ...f, frequence: e.target.value })} required />
              </Stack>
              <ErreurAlerte erreur={prescrire.error instanceof ErreurApi && prescrire.error.code === "conflit_allergie" ? null : prescrire.error} />
              <Button variant="contained" sx={{ alignSelf: "flex-start" }} onClick={() => prescrire.mutate()}
                      disabled={!med || !f.dose || !f.frequence || prescrire.isPending ||
                        (conflits.length > 0 && (!derogation || !justification.trim()))}>
                {t("prescriptions.prescrire")}
              </Button>
            </Stack>
          </CardContent>
        </Card>
      )}

      <TableauDonnees legende={t("dossier.onglets.prescriptions")} lignes={lignes} cle={(p) => p.id} colonnes={[
        { titre: t("prescriptions.medicament"), rendu: (p) => (
          <>{p.medicament_libelle}{p.alerte_allergie_ignoree && <Typography variant="caption" color="error" sx={{ display: "block" }}>{t("prescriptions.derogation")}</Typography>}</>
        ) },
        { titre: t("prescriptions.posologie"), rendu: (p) => `${p.dose} · ${p.voie} · ${p.frequence}` },
        { titre: t("prescriptions.prescripteur"), rendu: (p) => p.cree_par_nom },
        { titre: t("prescriptions.debut"), rendu: (p) => dateHeure(p.debut) },
        { titre: t("commun.actions"), rendu: (p) => peut("administrations.ecrire") && p.statut === "active" && (
          <Button size="small" onClick={() => { setAdministration(p); setQuantite("1"); }}>{t("prescriptions.administrer")}</Button>
        ) },
      ]} />

      {administration && (
        <Dialog open onClose={() => setAdministration(null)}>
          <DialogTitle>{t("prescriptions.administrer")} : {administration.medicament_libelle}</DialogTitle>
          <DialogContent>
            <Alert severity="info" sx={{ mb: 2 }}>{t("prescriptions.lienStock")}</Alert>
            <TextField type="number" label={t("prescriptions.quantite")} value={quantite} slotProps={{ htmlInput: { min: 1, max: 100 } }}
                       onChange={(e) => setQuantite(e.target.value)} />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => administrer.mutate({ statut: "refusee" })}>{t("prescriptions.refusee")}</Button>
            <Button onClick={() => administrer.mutate({ statut: "omise" })}>{t("prescriptions.omise")}</Button>
            <Button variant="contained" onClick={() => administrer.mutate({ statut: "donnee" })}>{t("prescriptions.donnee")}</Button>
          </DialogActions>
        </Dialog>
      )}
    </Stack>
  );
}
