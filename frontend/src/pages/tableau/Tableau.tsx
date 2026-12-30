import DownloadIcon from "@mui/icons-material/Download";
import {
  Box, Button, Card, CardContent, FormControl, InputLabel, MenuItem, Paper, Select, Stack, TextField, Tooltip,
  Typography,
} from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { lire, telecharger } from "../../api/client";
import { Service } from "../../api/types";
import { Chargement, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Indicateurs {
  occupation_lits?: { par_service: { service: string; lits_disponibles: number; lits_occupes: number; taux: number }[]; taux_global: number };
  delais_admission?: { admissions: number; mediane_minutes: number; p90_minutes: number };
  ruptures_stock: { articles_sous_seuil: number; alertes_periode: number; duree_moyenne_heures: number;
                    detail_sous_seuil: { article: string; quantite: number; seuil: number }[] };
  adoption?: { utilisateurs_actifs_par_role: Record<string, number>; admissions_saisies: number; prescriptions_saisies: number };
  portail?: { patients_inscrits: number; rendez_vous_pris_en_ligne: number; teleconsultations_realisees: number };
}

/** Tuile « chiffre clé » : la bonne forme pour UNE valeur (pas besoin de graphique). */
function Tuile({ libelle, valeur, aide }: { libelle: string; valeur: string; aide?: string }) {
  return (
    <Card variant="outlined" sx={{ minWidth: 180, flex: "1 1 180px" }}>
      <CardContent>
        <Typography variant="body2" color="text.secondary">{libelle}</Typography>
        <Typography variant="h4" component="p" sx={{ fontWeight: 600 }}>{valeur}</Typography>
        {aide && <Typography variant="caption" color="text.secondary">{aide}</Typography>}
      </CardContent>
    </Card>
  );
}

/**
 * Barres horizontales, une seule série (une seule teinte, pas de légende : le titre la nomme).
 * Barres fines, bout arrondi, valeur en texte (jamais la couleur seule), info-bulle au survol.
 */
function Barres({ titre, donnees, max, suffixe = "" }: {
  titre: string; donnees: { libelle: string; valeur: number; detail?: string }[]; max?: number; suffixe?: string;
}) {
  const plafond = max ?? Math.max(1, ...donnees.map((d) => d.valeur));
  return (
    <Paper variant="outlined" sx={{ p: 2, flex: "1 1 360px" }} component="figure" aria-label={titre}>
      <Typography variant="subtitle1" component="figcaption" gutterBottom sx={{ fontWeight: 600 }}>{titre}</Typography>
      <Stack spacing={1.25}>
        {donnees.map((d) => (
          <Tooltip key={d.libelle} title={d.detail ?? `${d.valeur}${suffixe}`} placement="top" arrow>
            <Box sx={{ display: "grid", gridTemplateColumns: "minmax(110px, 30%) 1fr 64px", alignItems: "center", gap: 1, py: 0.25 }}>
              <Typography variant="body2" noWrap>{d.libelle}</Typography>
              <Box sx={{ height: 12, bgcolor: "grey.100", borderRadius: "0 4px 4px 0" }}>
                <Box sx={{ height: "100%", width: `${Math.min(100, (100 * d.valeur) / plafond)}%`, bgcolor: "primary.main",
                           borderRadius: "0 4px 4px 0", minWidth: d.valeur > 0 ? 3 : 0 }} />
              </Box>
              <Typography variant="body2" sx={{ textAlign: "right" }}>{d.valeur}{suffixe}</Typography>
            </Box>
          </Tooltip>
        ))}
      </Stack>
    </Paper>
  );
}

const ilYa30Jours = () => new Date(Date.now() - 30 * 86_400_000).toISOString().slice(0, 10);

export default function Tableau() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const [debut, setDebut] = useState(ilYa30Jours());
  const [fin, setFin] = useState(new Date().toISOString().slice(0, 10));
  const [service, setService] = useState("");
  const params = `?debut=${debut}&fin=${fin}${service ? `&service=${service}` : ""}`;
  const d = useQuery({ queryKey: ["tableau", params], queryFn: () => lire<Indicateurs>(`/tableau/${params}`), refetchInterval: 60_000 });
  const services = useQuery({ queryKey: ["services"], queryFn: () => lire<Service[]>("/services/"), enabled: !!d.data?.occupation_lits });
  const complet = !!d.data?.occupation_lits;
  const h = (min: number) => (min >= 60 ? `${Math.floor(min / 60)} h ${String(Math.round(min % 60)).padStart(2, "0")}` : `${Math.round(min)} min`);

  return (
    <>
      <Titre action={
        <Button startIcon={<DownloadIcon />} variant="outlined" onClick={() =>
          telecharger(`/tableau/export.csv${params}`, `indicateurs_${debut}_${fin}.csv`).catch((e) => notifier(e.message, "error"))}>
          {t("tableau.exporterCsv")}
        </Button>
      }>{t("tableau.titre")}</Titre>

      {/* Filtres : une seule rangée au-dessus des graphiques. */}
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} sx={{ mb: 3 }}>
        <TextField type="date" size="small" label={t("tableau.du")} value={debut} onChange={(e) => setDebut(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        <TextField type="date" size="small" label={t("tableau.au")} value={fin} onChange={(e) => setFin(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} />
        {complet && (
          <FormControl size="small" sx={{ minWidth: 200 }}>
            <InputLabel id="tb-service">{t("lits.service")}</InputLabel>
            <Select labelId="tb-service" label={t("lits.service")} value={service} onChange={(e) => setService(e.target.value)}>
              <MenuItem value="">{t("commun.tous")}</MenuItem>
              {services.data?.map((s) => <MenuItem key={s.id} value={String(s.id)}>{s.nom}</MenuItem>)}
            </Select>
          </FormControl>
        )}
      </Stack>
      <ErreurAlerte erreur={d.error} />
      {d.isLoading && <Chargement />}

      {d.data && (
        <Stack spacing={3}>
          <Stack direction="row" sx={{ flexWrap: "wrap", gap: 2 }}>
            {complet && <Tuile libelle={t("tableau.occupation")} valeur={`${d.data.occupation_lits!.taux_global} %`} aide={t("tableau.tempsReel")} />}
            {d.data.delais_admission && (
              <>
                <Tuile libelle={t("tableau.delaiMedian")} valeur={h(d.data.delais_admission.mediane_minutes)}
                       aide={t("tableau.surAdmissions", { n: d.data.delais_admission.admissions })} />
                <Tuile libelle={t("tableau.delaiP90")} valeur={h(d.data.delais_admission.p90_minutes)} />
              </>
            )}
            <Tuile libelle={t("tableau.sousSeuil")} valeur={String(d.data.ruptures_stock.articles_sous_seuil)}
                   aide={t("tableau.dureeRupture", { h: d.data.ruptures_stock.duree_moyenne_heures })} />
            {d.data.portail && (
              <>
                <Tuile libelle={t("tableau.inscritsPortail")} valeur={String(d.data.portail.patients_inscrits)} />
                <Tuile libelle={t("tableau.rdvEnLigne")} valeur={String(d.data.portail.rendez_vous_pris_en_ligne)} />
                <Tuile libelle={t("tableau.teleconsultations")} valeur={String(d.data.portail.teleconsultations_realisees)} />
              </>
            )}
          </Stack>

          <Stack direction="row" sx={{ flexWrap: "wrap", gap: 2 }}>
            {complet && (
              <Barres titre={t("tableau.occupationParService")} max={100} suffixe=" %"
                      donnees={d.data.occupation_lits!.par_service.map((s) => ({
                        libelle: s.service, valeur: s.taux, detail: t("tableau.litsDetail", { occ: s.lits_occupes, dispo: s.lits_disponibles }) }))} />
            )}
            {d.data.adoption && (
              <Barres titre={t("tableau.actifsParRole")}
                      donnees={Object.entries(d.data.adoption.utilisateurs_actifs_par_role).map(([r, n]) => ({ libelle: t(`roles.${r}`), valeur: n }))} />
            )}
          </Stack>

          {complet && (
            <TableauDonnees legende={t("tableau.occupationParService")} lignes={d.data.occupation_lits!.par_service} cle={(s) => s.service}
              colonnes={[
                { titre: t("lits.service"), rendu: (s) => s.service },
                { titre: t("tableau.litsOccupes"), rendu: (s) => s.lits_occupes },
                { titre: t("tableau.litsDisponibles"), rendu: (s) => s.lits_disponibles },
                { titre: t("tableau.taux"), rendu: (s) => `${s.taux} %` },
              ]} />
          )}
          <Box>
            <Typography variant="h6" component="h2" gutterBottom>{t("tableau.articlesSousSeuil")}</Typography>
            <TableauDonnees legende={t("tableau.articlesSousSeuil")} lignes={d.data.ruptures_stock.detail_sous_seuil} cle={(a) => a.article}
              colonnes={[
                { titre: t("stocks.article"), rendu: (a) => a.article },
                { titre: t("stocks.quantite"), rendu: (a) => a.quantite },
                { titre: t("stocks.seuil"), rendu: (a) => a.seuil },
              ]} />
          </Box>
          <Typography variant="caption" color="text.secondary">{t("tableau.agregatsSeulement")}</Typography>
        </Stack>
      )}
    </>
  );
}
