/**
 * Finalisation de l'inscription au portail (compte créé sur la page Keycloak, sans rôle).
 *  - J'ai déjà un dossier : code d'activation remis par l'admission + date de naissance.
 *  - Je suis un nouveau patient : je crée mon dossier (refusé si le NAM existe déjà).
 */
import { Alert, Box, Button, MenuItem, Paper, Stack, Tab, Tabs, TextField, Typography } from "@mui/material";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer } from "../../api/client";
import { keycloak } from "../../auth/keycloak";
import { ErreurAlerte } from "../../composants/commun";

export default function Inscription() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const [mode, setMode] = useState<"code" | "nouveau">("code");
  const [code, setCode] = useState("");
  const [naissance, setNaissance] = useState("");
  const [f, setF] = useState({ nom: "", prenom: "", date_naissance: "", sexe: "X", nam: "", telephone: "" });

  const terminer = async () => {
    // Le rôle « patient » vient d'être ajouté dans Keycloak : on récupère un jeton à jour.
    await keycloak.updateToken(-1);
    await qc.invalidateQueries();
  };
  const activer = useMutation({
    mutationFn: () => envoyer("/inscription/activer/", { code, date_naissance: naissance }),
    onSuccess: terminer,
  });
  const creer = useMutation({ mutationFn: () => envoyer("/inscription/nouveau-dossier/", f), onSuccess: terminer });

  const soumettre = (e: FormEvent) => {
    e.preventDefault();
    if (mode === "code") activer.mutate(); else creer.mutate();
  };
  const champ = (cle: keyof typeof f, props: Record<string, unknown> = {}) => (
    <TextField label={t(`patients.champs.${cle}`)} value={f[cle]} onChange={(e) => setF({ ...f, [cle]: e.target.value })}
               required {...props} />
  );

  return (
    <Box sx={{ maxWidth: 640, mx: "auto" }}>
      <Typography variant="h5" component="h1" gutterBottom>{t("inscription.titre")}</Typography>
      <Typography sx={{ mb: 2 }}>{t("inscription.intro")}</Typography>
      <Tabs value={mode} onChange={(_, v) => setMode(v)} sx={{ mb: 2 }}>
        <Tab value="code" label={t("inscription.jaiUnDossier")} />
        <Tab value="nouveau" label={t("inscription.nouveauPatient")} />
      </Tabs>
      <Paper variant="outlined" component="form" onSubmit={soumettre} sx={{ p: 2 }}>
        <Stack spacing={2}>
          {mode === "code" ? (
            <>
              <Alert severity="info">{t("inscription.codeExplication")}</Alert>
              <ErreurAlerte erreur={activer.error} />
              <TextField label={t("inscription.code")} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
                         placeholder="XXXX-XXXX" required slotProps={{ htmlInput: { autoComplete: "one-time-code", maxLength: 12 } }} />
              <TextField type="date" label={t("patients.champs.date_naissance")} value={naissance}
                         onChange={(e) => setNaissance(e.target.value)} slotProps={{ inputLabel: { shrink: true } }} required />
              <Button type="submit" variant="contained" disabled={activer.isPending}>{t("inscription.relier")}</Button>
            </>
          ) : (
            <>
              <Alert severity="info">{t("inscription.nouveauExplication")}</Alert>
              <ErreurAlerte erreur={creer.error} />
              {champ("nom")}
              {champ("prenom")}
              {champ("date_naissance", { type: "date", slotProps: { inputLabel: { shrink: true } } })}
              <TextField select label={t("patients.champs.sexe")} value={f.sexe} onChange={(e) => setF({ ...f, sexe: e.target.value })}>
                {["F", "M", "X"].map((s) => <MenuItem key={s} value={s}>{t(`patients.sexe.${s}`)}</MenuItem>)}
              </TextField>
              {champ("nam", { helperText: t("patients.namAide"), slotProps: { htmlInput: { autoComplete: "off" } } })}
              {champ("telephone", { type: "tel", required: false })}
              <Button type="submit" variant="contained" disabled={creer.isPending}>{t("inscription.creerDossier")}</Button>
            </>
          )}
        </Stack>
      </Paper>
      <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>{t("portail.rprp")}</Typography>
    </Box>
  );
}
