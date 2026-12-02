import VideocamIcon from "@mui/icons-material/Videocam";
import { Alert, Button, Paper, Stack, Typography } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { lire } from "../../api/client";
import { Chargement, dateHeure, ErreurAlerte } from "../../composants/commun";

/**
 * Lien de téléconsultation unique et à durée limitée (section 3.4).
 * L'API ne révèle l'adresse de la salle qu'au patient concerné et à son médecin,
 * et seulement de 15 min avant à 30 min après le rendez-vous.
 */
export default function Teleconsultation() {
  const { jeton = "" } = useParams();
  const { t } = useTranslation();
  const salle = useQuery({
    queryKey: ["teleconsultation", jeton],
    queryFn: () => lire<{ valide: boolean; url?: string; debut?: string; detail?: string }>(`/teleconsultation/${jeton}/`),
    refetchInterval: 60_000,
  });
  if (salle.isLoading) return <Chargement />;
  return (
    <Paper variant="outlined" sx={{ p: 3, maxWidth: 640 }}>
      <Stack spacing={2}>
        <Typography variant="h5" component="h1">{t("rdv.teleconsultation")}</Typography>
        <ErreurAlerte erreur={salle.error} />
        {salle.data && !salle.data.valide && (
          <Alert severity="info">{t("rdv.lienPasActif", { debut: dateHeure(salle.data.debut) })}</Alert>
        )}
        {salle.data?.valide && salle.data.url && (
          <>
            <Alert severity="success">{t("rdv.salleOuverte")}</Alert>
            <Button variant="contained" size="large" startIcon={<VideocamIcon />} href={salle.data.url}
                    target="_blank" rel="noopener noreferrer">{t("rdv.rejoindre")}</Button>
          </>
        )}
      </Stack>
    </Paper>
  );
}
