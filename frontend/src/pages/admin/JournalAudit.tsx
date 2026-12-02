import { Chip, MenuItem, Stack, TextField } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { lire, Page } from "../../api/client";
import { dateHeure, ErreurAlerte, TableauDonnees, Titre } from "../../composants/commun";

interface Evenement { id: string; horodatage: string; utilisateur: string | null; roles: string[]; action: string;
                      ressource_type: string; ressource_id: string; patient_id: string | null; adresse_ip: string | null }

const ACTIONS = ["connexion", "consultation", "creation", "modification", "signature", "export", "acces_refuse", "bris_de_verre"];

/** Journal d'audit en lecture seule : qui, quoi, quel dossier, quand. Jamais le contenu clinique. */
export default function JournalAudit() {
  const { t } = useTranslation();
  const [action, setAction] = useState("");
  const [utilisateur, setUtilisateur] = useState("");
  const params = new URLSearchParams({ ...(action && { action }), ...(utilisateur && { utilisateur }) });
  const evts = useQuery({ queryKey: ["audit", params.toString()], queryFn: () => lire<Page<Evenement>>(`/audit/evenements/?${params}`) });
  return (
    <>
      <Titre>{t("audit.titre")}</Titre>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 2 }}>
        <TextField select size="small" label={t("audit.action")} value={action} onChange={(e) => setAction(e.target.value)} sx={{ minWidth: 200 }}>
          <MenuItem value="">{t("commun.tous")}</MenuItem>
          {ACTIONS.map((a) => <MenuItem key={a} value={a}>{t(`audit.actions.${a}`)}</MenuItem>)}
        </TextField>
        <TextField size="small" label={t("comptes.utilisateur")} value={utilisateur} onChange={(e) => setUtilisateur(e.target.value)} />
      </Stack>
      <ErreurAlerte erreur={evts.error} />
      <TableauDonnees legende={t("audit.titre")} lignes={evts.data?.results ?? []} cle={(e) => e.id} colonnes={[
        { titre: t("audit.quand"), rendu: (e) => dateHeure(e.horodatage) },
        { titre: t("comptes.utilisateur"), rendu: (e) => e.utilisateur ?? "—" },
        { titre: t("audit.action"), rendu: (e) => <Chip size="small" label={t(`audit.actions.${e.action}`)}
          color={e.action === "acces_refuse" ? "error" : e.action === "bris_de_verre" ? "warning" : "default"} /> },
        { titre: t("audit.ressource"), rendu: (e) => `${e.ressource_type} ${e.ressource_id ? `#${e.ressource_id.slice(0, 8)}` : ""}` },
        { titre: t("audit.dossier"), rendu: (e) => (e.patient_id ? e.patient_id.slice(0, 8) : "—") },
        { titre: "IP", rendu: (e) => e.adresse_ip ?? "—" },
      ]} />
    </>
  );
}
