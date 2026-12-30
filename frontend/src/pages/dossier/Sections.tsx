/**
 * Sections « simples » du dossier : une liste + un petit formulaire d'ajout.
 * Le formulaire n'apparaît que si le rôle peut écrire (et l'API revérifie).
 */
import { Box, Button, Chip, MenuItem, Paper, Stack, Switch, TextField, Typography } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire } from "../../api/client";
import { useMoi } from "../../auth/moi";
import { Colonne, date, dateHeure, ErreurAlerte, TableauDonnees, useNotifier } from "../../composants/commun";
import { useRessource } from "./outils";

type Ligne = Record<string, unknown> & { id: string };

function Section({ titre, patientId, ressource, permission, colonnes, formulaire, initial, horodatage }: {
  titre: string; patientId: string; ressource: string; permission: string; colonnes: Colonne<Ligne>[];
  formulaire?: (v: Record<string, string>, maj: (k: string, val: string) => void) => ReactNode;
  initial?: Record<string, string>;
  /** Champ date/heure rempli avec « maintenant » au moment de l'envoi (ex. mesure_le). */
  horodatage?: string;
}) {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const notifier = useNotifier();
  const { lignes, creer, liste } = useRessource<Ligne>(patientId, ressource);
  const [v, setV] = useState<Record<string, string>>(initial ?? {});
  const soumettre = (e: FormEvent) => {
    e.preventDefault();
    const donnees: Record<string, string> = Object.fromEntries(Object.entries(v).filter(([, val]) => val !== ""));
    if (horodatage) donnees[horodatage] = new Date().toISOString();
    creer.mutate(donnees, { onSuccess: () => { setV(initial ?? {}); notifier(t("commun.enregistre")); } });
  };
  return (
    <Box component="section">
      <Typography variant="h6" component="h2" gutterBottom>{titre}</Typography>
      <ErreurAlerte erreur={liste.error} />
      {formulaire && peut(permission) && (
        <Paper variant="outlined" component="form" onSubmit={soumettre} sx={{ p: 1.5, mb: 1 }}>
          <Stack direction={{ xs: "column", md: "row" }} spacing={1} useFlexGap sx={{ alignItems: { md: "center" }, flexWrap: "wrap" }}>
            {formulaire(v, (k, val) => setV((prev) => ({ ...prev, [k]: val })))}
            <Button type="submit" variant="contained" disabled={creer.isPending}>{t("commun.ajouter")}</Button>
          </Stack>
          <ErreurAlerte erreur={creer.error} />
        </Paper>
      )}
      <TableauDonnees legende={titre} lignes={lignes} cle={(l) => l.id} colonnes={colonnes} />
    </Box>
  );
}

const champ = (t: (k: string) => string, v: Record<string, string>, maj: (k: string, val: string) => void,
               cle: string, props: Record<string, unknown> = {}) => (
  <TextField key={cle} size="small" label={t(`champs.${cle}`)} value={v[cle] ?? ""} onChange={(e) => maj(cle, e.target.value)} {...props} />
);

export function Allergies({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const principes = useQuery({ queryKey: ["principes"], queryFn: () => lire<{ id: number; nom: string }[]>("/principes-actifs/") });
  return (
    <Section titre={t("dossier.allergies")} patientId={patientId} ressource="allergies" permission="allergies.ecrire"
      initial={{ severite: "moderee" }}
      formulaire={(v, maj) => [
        <TextField key="pa" select size="small" label={t("champs.principe_actif")} value={v.principe_actif ?? ""}
                   onChange={(e) => maj("principe_actif", e.target.value)} sx={{ minWidth: 200 }}>
          <MenuItem value="">—</MenuItem>
          {principes.data?.map((p) => <MenuItem key={p.id} value={String(p.id)}>{p.nom}</MenuItem>)}
        </TextField>,
        champ(t, v, maj, "substance_libre"),
        champ(t, v, maj, "reaction"),
        <TextField key="sev" select size="small" label={t("champs.severite")} value={v.severite}
                   onChange={(e) => maj("severite", e.target.value)} sx={{ minWidth: 150 }}>
          {["legere", "moderee", "grave"].map((s) => <MenuItem key={s} value={s}>{t(`dossier.severite.${s}`)}</MenuItem>)}
        </TextField>,
      ]}
      colonnes={[
        { titre: t("champs.substance"), rendu: (l) => String(l.principe_actif_nom ?? l.substance_libre) },
        { titre: t("champs.reaction"), rendu: (l) => String(l.reaction || "—") },
        { titre: t("champs.severite"), rendu: (l) => <Chip size="small" color={l.severite === "grave" ? "error" : "warning"} label={t(`dossier.severite.${l.severite}`)} /> },
        { titre: t("champs.statut"), rendu: (l) => t(`dossier.statutAllergie.${l.statut}`) },
      ]} />
  );
}

export function Diagnostics({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  return (
    <Section titre={t("dossier.diagnostics")} patientId={patientId} ressource="diagnostics" permission="diagnostics.ecrire"
      formulaire={(v, maj) => [champ(t, v, maj, "code_cim10", { sx: { width: 130 } }), champ(t, v, maj, "libelle", { required: true })]}
      colonnes={[
        { titre: "CIM-10", rendu: (l) => String(l.code_cim10 || "—") },
        { titre: t("champs.libelle"), rendu: (l) => String(l.libelle) },
        { titre: t("champs.statut"), rendu: (l) => t(`dossier.statutDiagnostic.${l.statut}`) },
        { titre: t("champs.auteur"), rendu: (l) => String(l.cree_par_nom) },
      ]} />
  );
}

export function Antecedents({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  return (
    <Section titre={t("dossier.antecedents")} patientId={patientId} ressource="antecedents" permission="antecedents.ecrire"
      initial={{ type: "medical" }}
      formulaire={(v, maj) => [
        <TextField key="type" select size="small" label={t("champs.type")} value={v.type} onChange={(e) => maj("type", e.target.value)} sx={{ minWidth: 150 }}>
          {["medical", "chirurgical", "familial"].map((s) => <MenuItem key={s} value={s}>{t(`dossier.typeAntecedent.${s}`)}</MenuItem>)}
        </TextField>,
        champ(t, v, maj, "description", { required: true, sx: { minWidth: 260 } }),
      ]}
      colonnes={[
        { titre: t("champs.type"), rendu: (l) => t(`dossier.typeAntecedent.${l.type}`) },
        { titre: t("champs.description"), rendu: (l) => String(l.description) },
      ]} />
  );
}

export function SignesVitaux({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const nombre = (cle: string, v: Record<string, string>, maj: (k: string, val: string) => void) =>
    champ(t, v, maj, cle, { type: "number", sx: { width: 120 } });
  return (
    <Section titre={t("dossier.onglets.vitaux")} patientId={patientId} ressource="signes-vitaux" permission="soins.ecrire" horodatage="mesure_le"
      formulaire={(v, maj) => ["temperature_c", "frequence_cardiaque", "tension_systolique", "tension_diastolique",
                               "saturation_o2", "douleur"].map((c) => nombre(c, v, maj))}
      colonnes={[
        { titre: t("champs.mesure_le"), rendu: (l) => dateHeure(String(l.mesure_le)) },
        { titre: "T° (°C)", rendu: (l) => String(l.temperature_c ?? "—") },
        { titre: t("champs.fc"), rendu: (l) => String(l.frequence_cardiaque ?? "—") },
        { titre: t("champs.ta"), rendu: (l) => (l.tension_systolique ? `${l.tension_systolique}/${l.tension_diastolique}` : "—") },
        { titre: "SpO₂ (%)", rendu: (l) => String(l.saturation_o2 ?? "—") },
        { titre: t("champs.douleur"), rendu: (l) => String(l.douleur ?? "—") },
      ]} />
  );
}

export function Soins({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  return (
    <Section titre={t("dossier.onglets.soins")} patientId={patientId} ressource="soins" permission="soins.ecrire" horodatage="realise_le"
      formulaire={(v, maj) => [champ(t, v, maj, "description", { required: true, sx: { minWidth: 320 } })]}
      colonnes={[
        { titre: t("champs.realise_le"), rendu: (l) => dateHeure(String(l.realise_le)) },
        { titre: t("champs.description"), rendu: (l) => String(l.description) },
        { titre: t("champs.auteur"), rendu: (l) => String(l.cree_par_nom) },
      ]} />
  );
}

export function Resultats({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const qc = useQueryClient();
  const publier = useMutation({
    mutationFn: (id: string) => envoyer(`/patients/${patientId}/resultats/${id}/publier/`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dossier", patientId, "resultats"] }),
  });
  return (
    <Section titre={t("dossier.onglets.resultats")} patientId={patientId} ressource="resultats" permission="resultats.ecrire" horodatage="preleve_le"
      formulaire={(v, maj) => [champ(t, v, maj, "type_examen", { required: true }), champ(t, v, maj, "valeur"),
        champ(t, v, maj, "unite", { sx: { width: 100 } }), champ(t, v, maj, "valeurs_reference")]}
      colonnes={[
        { titre: t("champs.type_examen"), rendu: (l) => String(l.type_examen) },
        { titre: t("champs.valeur"), rendu: (l) => `${l.valeur} ${l.unite}` },
        { titre: t("champs.valeurs_reference"), rendu: (l) => String(l.valeurs_reference || "—") },
        { titre: t("champs.preleve_le"), rendu: (l) => date(String(l.preleve_le)) },
        { titre: t("resultats.portail"), rendu: (l) => (l.publie_au_patient
          ? <Chip size="small" color="success" label={t("resultats.publie")} />
          : peut("resultats.ecrire")
            ? <Button size="small" onClick={() => publier.mutate(l.id)}>{t("resultats.publier")}</Button>
            : <Chip size="small" label={t("resultats.nonPublie")} />) },
      ]} />
  );
}

export function Consentements({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const qc = useQueryClient();
  const cle = ["consentements", patientId];
  const etat = useQuery({ queryKey: cle, queryFn: () => lire<{ finalite: string; libelle: string; accorde: boolean }[]>(
    `/patients/${patientId}/consentements/`) });
  const saisir = useMutation({
    mutationFn: (d: { finalite: string; accorde: boolean }) => envoyer(`/patients/${patientId}/consentements/`, d),
    onSuccess: () => qc.invalidateQueries({ queryKey: cle }),
  });
  return (
    <Box component="section">
      <Typography variant="h6" component="h2" gutterBottom>{t("dossier.onglets.consentements")}</Typography>
      <ErreurAlerte erreur={etat.error ?? saisir.error} />
      {etat.data?.map((c) => (
        <Stack key={c.finalite} direction="row" sx={{ alignItems: "center", justifyContent: "space-between", py: 0.5 }}>
          <Typography id={`cons-${c.finalite}`}>{c.libelle}</Typography>
          {peut("consentements.saisir")
            ? <Switch checked={c.accorde} slotProps={{ input: { "aria-labelledby": `cons-${c.finalite}` } }}
                      onChange={(e) => saisir.mutate({ finalite: c.finalite, accorde: e.target.checked })} />
            : <Chip size="small" color={c.accorde ? "success" : "default"} label={c.accorde ? t("commun.oui") : t("commun.non")} />}
        </Stack>
      ))}
    </Box>
  );
}
