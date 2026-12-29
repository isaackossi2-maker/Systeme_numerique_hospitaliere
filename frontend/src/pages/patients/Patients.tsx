import {
  Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, List, ListItem, MenuItem, Stack, Tab, Tabs,
  TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink, useNavigate } from "react-router-dom";

import { envoyer, ErreurApi, lire, Page } from "../../api/client";
import { PatientResume } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { Chargement, date, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

const VIDE = { nom: "", prenom: "", date_naissance: "", sexe: "X", nam: "", courriel: "", telephone: "" };

function Inscription({ ouvert, fermer }: { ouvert: boolean; fermer: () => void }) {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const navigate = useNavigate();
  const [f, setF] = useState(VIDE);
  const [doublons, setDoublons] = useState<PatientResume[] | null>(null);
  const creer = useMutation({
    mutationFn: (confirmer: boolean) => envoyer<{ id: string }>("/patients/", { ...f, confirmer_doublon: confirmer }),
    onSuccess: (p) => { notifier(t("patients.inscrit")); fermer(); setF(VIDE); setDoublons(null); navigate(`/patients/${p.id}`); },
    onError: (e) => {
      if (e instanceof ErreurApi && e.code === "doublon_possible") setDoublons(e.donnees.candidats as PatientResume[]);
    },
  });
  const champ = (cle: keyof typeof VIDE, props: Record<string, unknown> = {}) => (
    <TextField label={t(`patients.champs.${cle}`)} value={f[cle]} onChange={(e) => setF({ ...f, [cle]: e.target.value })}
               {...props} />
  );
  const soumettre = (e: FormEvent) => { e.preventDefault(); creer.mutate(false); };
  return (
    <Dialog open={ouvert} onClose={fermer} fullWidth maxWidth="sm">
      <form onSubmit={soumettre}>
        <DialogTitle>{t("patients.inscrire")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {!doublons && <ErreurAlerte erreur={creer.error} />}
            <Alert severity="info">{t("patients.minimisation")}</Alert>
            {champ("nom", { required: true })}
            {champ("prenom", { required: true })}
            {champ("date_naissance", { type: "date", required: true, slotProps: { inputLabel: { shrink: true } } })}
            <TextField select label={t("patients.champs.sexe")} value={f.sexe} onChange={(e) => setF({ ...f, sexe: e.target.value })}>
              {["F", "M", "X"].map((s) => <MenuItem key={s} value={s}>{t(`patients.sexe.${s}`)}</MenuItem>)}
            </TextField>
            {champ("nam", { required: true, helperText: t("patients.namAide"), slotProps: { htmlInput: { autoComplete: "off" } } })}
            {champ("courriel", { type: "email" })}
            {champ("telephone", { type: "tel" })}
            {doublons && (
              <Alert severity="warning">
                {t("patients.doublonPossible")}
                <List dense>
                  {doublons.map((d) => (
                    <ListItem key={d.id}><RouterLink to={`/patients/${d.id}`}>{d.nom}, {d.prenom} ({d.date_naissance})</RouterLink></ListItem>
                  ))}
                </List>
                <Button color="warning" variant="outlined" onClick={() => creer.mutate(true)}>{t("patients.confirmerDoublon")}</Button>
              </Alert>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={fermer}>{t("commun.annuler")}</Button>
          <Button type="submit" variant="contained" disabled={creer.isPending}>{t("patients.inscrire")}</Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

/**
 * Code d'activation du portail, à remettre EN PERSONNE au patient (ou par un canal vérifié).
 * Il n'est affiché qu'une fois : la base n'en garde que l'empreinte.
 */
function CodeActivation({ patient, fermer }: { patient: PatientResume; fermer: () => void }) {
  const { t } = useTranslation();
  const generer = useMutation({
    mutationFn: () => envoyer<{ code: string; expire_le: string }>(`/patients/${patient.id}/code-activation/`),
  });
  return (
    <Dialog open onClose={fermer} fullWidth maxWidth="xs">
      <DialogTitle>{t("codeActivation.titre", { nom: `${patient.prenom} ${patient.nom}` })}</DialogTitle>
      <DialogContent>
        <ErreurAlerte erreur={generer.error} />
        {generer.data ? (
          <Stack spacing={2} sx={{ alignItems: "center" }}>
            <Typography variant="h3" component="p" sx={{ fontFamily: "monospace", letterSpacing: 2 }} aria-live="polite">
              {generer.data.code}
            </Typography>
            <Typography variant="body2">{t("codeActivation.expire", { date: date(generer.data.expire_le) })}</Typography>
            <Alert severity="warning">{t("codeActivation.uneFois")}</Alert>
          </Stack>
        ) : (
          <Alert severity="info">{t("codeActivation.explication")}</Alert>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={fermer}>{t("commun.fermer")}</Button>
        {!generer.data && (
          <Button variant="contained" onClick={() => generer.mutate()} disabled={generer.isPending}>
            {t("codeActivation.generer")}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}

export default function Patients() {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const clinicien = peut("notes.lire");
  const [onglet, setOnglet] = useState(clinicien ? "mes" : "recherche");
  const [q, setQ] = useState("");
  const [recherche, setRecherche] = useState("");
  const [inscription, setInscription] = useState(false);
  const [codePour, setCodePour] = useState<PatientResume | null>(null);
  const url = onglet === "mes" ? "/patients/?mes_patients=1" : `/patients/?q=${encodeURIComponent(recherche)}`;
  const patients = useQuery({ queryKey: ["patients", url], queryFn: () => lire<Page<PatientResume>>(url),
                              enabled: onglet === "mes" || recherche.length >= 2 });
  return (
    <>
      <Titre action={peut("patients.ecrire") && peut("admissions.gerer") && (
        <Button variant="contained" onClick={() => setInscription(true)}>{t("patients.inscrire")}</Button>
      )}>{t("patients.titre")}</Titre>
      {clinicien && (
        <Tabs value={onglet} onChange={(_, v) => setOnglet(v)} sx={{ mb: 2 }}>
          <Tab value="mes" label={t("patients.mesPatients")} />
          <Tab value="recherche" label={t("patients.rechercher")} />
        </Tabs>
      )}
      {onglet === "recherche" && (
        <Stack component="form" direction="row" spacing={1} sx={{ mb: 2 }}
               onSubmit={(e) => { e.preventDefault(); setRecherche(q.trim()); }}>
          <TextField size="small" label={t("patients.nomOuPrenom")} value={q} onChange={(e) => setQ(e.target.value)} />
          <Button type="submit" variant="outlined">{t("commun.rechercher")}</Button>
        </Stack>
      )}
      <ErreurAlerte erreur={patients.error} />
      {patients.isLoading && patients.fetchStatus !== "idle" ? <Chargement /> : (
        <TableauDonnees legende={t("patients.titre")} lignes={patients.data?.results ?? []} cle={(p) => p.id}
          vide={onglet === "recherche" && recherche.length < 2 ? t("patients.tapez2") : undefined}
          colonnes={[
            { titre: t("patients.champs.nom"), rendu: (p) => clinicien
              ? <RouterLink to={`/patients/${p.id}`}>{p.nom.toUpperCase()}</RouterLink> : p.nom.toUpperCase() },
            { titre: t("patients.champs.prenom"), rendu: (p) => p.prenom },
            { titre: t("patients.champs.date_naissance"), rendu: (p) => date(p.date_naissance) },
            ...(peut("patients.activation_portail") ? [{
              titre: t("commun.actions"),
              rendu: (p: PatientResume) => <Button size="small" onClick={() => setCodePour(p)}>{t("codeActivation.bouton")}</Button>,
            }] : []),
          ]} />
      )}
      {codePour && <CodeActivation patient={codePour} fermer={() => setCodePour(null)} />}
      {clinicien && onglet === "recherche" && <Alert severity="info" sx={{ mt: 2 }}>{t("patients.lienDeSoins")}</Alert>}
      <Inscription ouvert={inscription} fermer={() => setInscription(false)} />
    </>
  );
}
