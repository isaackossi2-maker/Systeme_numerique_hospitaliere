/**
 * Portail patient (section 3.6). Le patient ne voit QUE ses données : l'API le
 * reconnaît par son jeton, aucune URL ne contient d'identifiant de patient.
 */
import DownloadIcon from "@mui/icons-material/Download";
import WarningIcon from "@mui/icons-material/Warning";
import {
  Alert, Box, Button, Chip, MenuItem, Paper, Stack, Switch, Tab, Tabs, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { envoyer, lire, Page, telecharger } from "../../api/client";
import { RendezVous } from "../../api/types";
import { date, dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";
import PriseRendezVous from "../../composants/PriseRendezVous";

function MesRendezVous() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [prise, setPrise] = useState(false);
  const rdv = useQuery({ queryKey: ["portail-rdv"], queryFn: () => lire<Page<RendezVous>>("/portail/rendezvous/") });
  const annuler = useMutation({
    mutationFn: (id: string) => envoyer(`/portail/rendezvous/${id}/annuler/`),
    onSuccess: () => { notifier(t("rdv.annule")); void qc.invalidateQueries({ queryKey: ["portail-rdv"] }); },
  });
  return (
    <Stack spacing={2}>
      <ErreurAlerte erreur={rdv.error ?? annuler.error} />
      <TableauDonnees legende={t("portail.mesRendezVous")} lignes={rdv.data?.results ?? []} cle={(r) => r.id} colonnes={[
        { titre: t("rdv.quand"), rendu: (r) => dateHeure(r.debut) },
        { titre: t("rdv.medecin"), rendu: (r) => r.medecin_nom },
        { titre: t("rdv.type"), rendu: (r) => t(`rdv.types.${r.type}`) },
        { titre: t("champs.statut"), rendu: (r) => t(`rdv.statuts.${r.statut}`) },
        { titre: t("commun.actions"), rendu: (r) => r.statut === "planifie" && new Date(r.debut) > new Date() && (
          <Stack direction="row" spacing={1}>
            {r.teleconsultation && <Button size="small" component={RouterLink} to={r.teleconsultation}>{t("rdv.rejoindre")}</Button>}
            <Button size="small" color="warning" onClick={() => {
              if (window.confirm(t("rdv.confirmerAnnulation"))) annuler.mutate(r.id);
            }}>{t("commun.annuler")}</Button>
          </Stack>
        ) },
      ]} />
      {prise ? (
        <Paper variant="outlined" sx={{ p: 2 }}>
          <Typography variant="h6" component="h2" gutterBottom>{t("rdv.prendre")}</Typography>
          <PriseRendezVous urlCreation="/portail/rendezvous/" surSucces={() => {
            notifier(t("rdv.reserve")); setPrise(false); void qc.invalidateQueries({ queryKey: ["portail-rdv"] });
          }} />
        </Paper>
      ) : <Button variant="contained" sx={{ alignSelf: "flex-start" }} onClick={() => setPrise(true)}>{t("rdv.prendre")}</Button>}
    </Stack>
  );
}

function MesResultats() {
  const { t } = useTranslation();
  const r = useQuery({ queryKey: ["portail-resultats"], queryFn: () => lire<Page<{ id: string; type_examen: string; valeur: string;
    unite: string; valeurs_reference: string; interpretation: string; preleve_le: string }>>("/portail/resultats/") });
  return (
    <>
      <Alert severity="info" sx={{ mb: 2 }}>{t("portail.resultatsPublies")}</Alert>
      <ErreurAlerte erreur={r.error} />
      <TableauDonnees legende={t("portail.mesResultats")} lignes={r.data?.results ?? []} cle={(x) => x.id} colonnes={[
        { titre: t("champs.type_examen"), rendu: (x) => x.type_examen },
        { titre: t("champs.valeur"), rendu: (x) => `${x.valeur} ${x.unite}` },
        { titre: t("champs.valeurs_reference"), rendu: (x) => x.valeurs_reference || "—" },
        { titre: t("champs.preleve_le"), rendu: (x) => date(x.preleve_le) },
      ]} />
    </>
  );
}

function MesConsentements() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const c = useQuery({ queryKey: ["portail-consentements"], queryFn: () => lire<{
    etat: { finalite: string; libelle: string; accorde: boolean }[];
    historique: { id: string; finalite_libelle: string; accorde: boolean; mode: string; cree_le: string }[] }>("/portail/consentements/") });
  const changer = useMutation({
    mutationFn: (d: { finalite: string; accorde: boolean }) => envoyer("/portail/consentements/", d),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["portail-consentements"] }),
  });
  return (
    <Stack spacing={2}>
      <Alert severity="info">{t("portail.consentementsExplication")}</Alert>
      <ErreurAlerte erreur={c.error ?? changer.error} />
      <Paper variant="outlined">
        {c.data?.etat.map((e) => (
          <Stack key={e.finalite} direction="row" sx={{ alignItems: "center", justifyContent: "space-between", px: 2, py: 1, borderBottom: 1, borderColor: "divider" }}>
            <Typography id={`p-${e.finalite}`}>{e.libelle}</Typography>
            <Switch checked={e.accorde} slotProps={{ input: { "aria-labelledby": `p-${e.finalite}` } }}
                    onChange={(ev) => changer.mutate({ finalite: e.finalite, accorde: ev.target.checked })} />
          </Stack>
        ))}
      </Paper>
      <Typography variant="h6" component="h2">{t("portail.historique")}</Typography>
      <TableauDonnees legende={t("portail.historique")} lignes={c.data?.historique ?? []} cle={(h) => h.id} colonnes={[
        { titre: t("rdv.quand"), rendu: (h) => dateHeure(h.cree_le) },
        { titre: t("portail.finalite"), rendu: (h) => h.finalite_libelle },
        { titre: t("portail.decision"), rendu: (h) => <Chip size="small" color={h.accorde ? "success" : "default"}
                                                            label={h.accorde ? t("portail.accorde") : t("portail.retire")} /> },
        { titre: t("portail.mode"), rendu: (h) => t(`portail.modes.${h.mode}`) },
      ]} />
    </Stack>
  );
}

function MesDemandes() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [type, setType] = useState("acces");
  const [description, setDescription] = useState("");
  const d = useQuery({ queryKey: ["portail-demandes"], queryFn: () => lire<Page<{ id: string; type_libelle: string; statut: string;
    cree_le: string; echeance: string; jours_restants: number; reponse: string }>>("/portail/demandes/") });
  const creer = useMutation({
    mutationFn: () => envoyer("/portail/demandes/", { type, description }),
    onSuccess: () => { notifier(t("demandes.envoyee")); setDescription(""); void qc.invalidateQueries({ queryKey: ["portail-demandes"] }); },
  });
  return (
    <Stack spacing={2}>
      <Paper variant="outlined" sx={{ p: 2 }}>
        <Typography variant="h6" component="h2" gutterBottom>{t("demandes.nouvelle")}</Typography>
        <Typography variant="body2" sx={{ mb: 2 }}>{t("demandes.explication")}</Typography>
        <Stack spacing={2}>
          <ErreurAlerte erreur={creer.error} />
          <TextField select label={t("champs.type")} value={type} onChange={(e) => setType(e.target.value)} sx={{ maxWidth: 360 }}>
            <MenuItem value="acces">{t("demandes.types.acces")}</MenuItem>
            <MenuItem value="rectification">{t("demandes.types.rectification")}</MenuItem>
          </TextField>
          <TextField label={t("champs.description")} multiline minRows={2} value={description} onChange={(e) => setDescription(e.target.value)}
                     required={type === "rectification"} />
          <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
            <Button variant="contained" onClick={() => creer.mutate()}>{t("demandes.envoyer")}</Button>
            <Button startIcon={<DownloadIcon />} variant="outlined"
                    onClick={() => telecharger("/portail/export/", "mon-dossier-saint-charles.json")
                      .then(() => qc.invalidateQueries({ queryKey: ["portail-demandes"] }))
                      .catch((e) => notifier(e.message, "error"))}>
              {t("demandes.portabilite")}
            </Button>
          </Stack>
        </Stack>
      </Paper>
      <TableauDonnees legende={t("portail.mesDemandes")} lignes={d.data?.results ?? []} cle={(x) => x.id} colonnes={[
        { titre: t("champs.type"), rendu: (x) => x.type_libelle },
        { titre: t("demandes.recue"), rendu: (x) => date(x.cree_le) },
        { titre: t("champs.statut"), rendu: (x) => t(`demandes.statuts.${x.statut}`) },
        { titre: t("demandes.echeance"), rendu: (x) => `${date(x.echeance)}${["recue", "en_traitement"].includes(x.statut)
          ? ` (${t("demandes.joursRestants", { n: x.jours_restants })})` : ""}` },
        { titre: t("demandes.reponse"), rendu: (x) => x.reponse || "—" },
      ]} />
      <Typography variant="body2" color="text.secondary">{t("portail.rprp")}</Typography>
    </Stack>
  );
}

function AccesAMonDossier() {
  const { t } = useTranslation();
  const a = useQuery({ queryKey: ["portail-acces"], queryFn: () => lire<{ horodatage: string; action: string; personne: string;
    roles: string[]; urgence: boolean }[]>("/portail/acces/") });
  return (
    <>
      <Alert severity="info" sx={{ mb: 2 }}>{t("portail.accesExplication")}</Alert>
      <ErreurAlerte erreur={a.error} />
      <TableauDonnees legende={t("portail.accesDossier")} lignes={a.data ?? []} cle={(x) => `${x.horodatage}-${x.personne}-${x.action}`} colonnes={[
        { titre: t("rdv.quand"), rendu: (x) => dateHeure(x.horodatage) },
        { titre: t("portail.qui"), rendu: (x) => x.personne },
        { titre: t("comptes.roles"), rendu: (x) => x.roles.map((r) => t(`roles.${r}`)).join(", ") },
        { titre: t("audit.action"), rendu: (x) => (
          <>{x.action}{x.urgence && <Chip size="small" color="warning" icon={<WarningIcon />} sx={{ ml: 1 }} label={t("portail.urgence")} />}</>
        ) },
      ]} />
    </>
  );
}

const ONGLETS = ["rendezvous", "resultats", "consentements", "demandes", "acces"];

export default function Portail() {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const profil = useQuery({ queryKey: ["portail-profil"], queryFn: () => lire<{ prenom: string; nom: string }>("/portail/profil/") });
  const actif = ONGLETS.find((o) => pathname.startsWith(`/portail/${o}`)) ?? "rendezvous";
  return (
    <Box>
      <Titre>{t("portail.bonjour", { prenom: profil.data?.prenom ?? "" })}</Titre>
      <Tabs value={actif} variant="scrollable" allowScrollButtonsMobile sx={{ mb: 2 }}>
        {ONGLETS.map((o) => <Tab key={o} value={o} label={t(`portail.onglets.${o}`)} component={RouterLink} to={`/portail/${o}`} />)}
      </Tabs>
      <Routes>
        <Route index element={<Navigate to="rendezvous" replace />} />
        <Route path="rendezvous" element={<MesRendezVous />} />
        <Route path="resultats" element={<MesResultats />} />
        <Route path="consentements" element={<MesConsentements />} />
        <Route path="demandes" element={<MesDemandes />} />
        <Route path="acces" element={<AccesAMonDossier />} />
      </Routes>
    </Box>
  );
}
