import { Alert, Box, Button, Chip, FormControlLabel, MenuItem, Stack, Switch, TextField, Typography } from "@mui/material";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, ErreurApi, lire } from "../api/client";
import { Clinicien, Creneau } from "../api/types";
import { ErreurAlerte } from "./commun";

/** Choix du médecin, du jour et d'un créneau libre. Utilisé par le portail ET par l'admission. */
export default function PriseRendezVous({ urlCreation, extra, surSucces }: {
  urlCreation: string; extra?: Record<string, unknown>; surSucces: () => void;
}) {
  const { t } = useTranslation();
  const [medecin, setMedecin] = useState("");
  // Initialiseur « paresseux » : la fonction n'est appelée qu'au PREMIER rendu.
  // Appeler Date.now() directement dans le corps du composant le rendrait impur
  // (résultat différent à chaque rendu), ce que React interdit.
  const [jour, setJour] = useState(() => new Date(Date.now() + 86_400_000).toISOString().slice(0, 10));
  const [virtuel, setVirtuel] = useState(false);
  const medecins = useQuery({ queryKey: ["medecins"], queryFn: () => lire<Clinicien[]>("/comptes/cliniciens/") });
  const creneaux = useQuery({
    queryKey: ["creneaux", medecin, jour],
    queryFn: () => lire<Creneau[]>(`/creneaux/?medecin=${medecin}&date=${jour}`),
    enabled: !!medecin && !!jour,
  });
  const reserver = useMutation({
    mutationFn: (c: Creneau) => envoyer(urlCreation, { ...extra, medecin: Number(medecin), debut: c.debut, fin: c.fin,
                                                       type: virtuel ? "virtuel" : "presentiel" }),
    onSuccess: surSucces,
    // 409 : quelqu'un vient de prendre ce créneau -> on recharge les créneaux.
    onError: (e) => { if (e instanceof ErreurApi && e.statut === 409) void creneaux.refetch(); },
  });
  const proposes = (creneaux.data ?? []).filter((c) => !virtuel || c.virtuel_permis);
  return (
    <Stack spacing={2}>
      <ErreurAlerte erreur={reserver.error} />
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        <TextField select label={t("rdv.medecin")} value={medecin} onChange={(e) => setMedecin(e.target.value)} sx={{ minWidth: 240 }}>
          {medecins.data?.map((m) => <MenuItem key={m.id} value={String(m.id)}>{m.nom}{m.service && ` (${m.service})`}</MenuItem>)}
        </TextField>
        <TextField type="date" label={t("rdv.jour")} value={jour} onChange={(e) => setJour(e.target.value)}
                   slotProps={{ inputLabel: { shrink: true }, htmlInput: { min: new Date().toISOString().slice(0, 10) } }} />
        <FormControlLabel control={<Switch checked={virtuel} onChange={(e) => setVirtuel(e.target.checked)} />}
                          label={t("rdv.teleconsultation")} />
      </Stack>
      {medecin && (
        <Box>
          <Typography variant="subtitle2" gutterBottom>{t("rdv.creneauxLibres")}</Typography>
          {proposes.length === 0 && !creneaux.isLoading && <Alert severity="info">{t("rdv.aucunCreneau")}</Alert>}
          <Stack direction="row" sx={{ flexWrap: "wrap", gap: 1 }}>
            {proposes.map((c) => (
              <Chip key={c.debut} clickable color="primary" variant="outlined" disabled={reserver.isPending}
                    label={new Date(c.debut).toLocaleTimeString("fr-CA", { hour: "2-digit", minute: "2-digit" })}
                    onClick={() => reserver.mutate(c)} />
            ))}
          </Stack>
        </Box>
      )}
      {!medecin && <Button disabled>{t("rdv.choisirMedecin")}</Button>}
    </Stack>
  );
}
