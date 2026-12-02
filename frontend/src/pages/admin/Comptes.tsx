/**
 * Administrateur système (TI) : inviter le personnel, gérer rôles et service,
 * désactiver, renvoyer l'invitation, réinitialiser la 2FA. Aucun accès clinique.
 */
import PersonAddIcon from "@mui/icons-material/PersonAdd";
import {
  Alert, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, FormGroup,
  FormLabel, Menu, MenuItem, Stack, Tab, Tabs, TextField,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire, modifier, Page } from "../../api/client";
import { Service } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Compte { id: number; username: string; first_name: string; last_name: string; email: string; is_active: boolean;
                   roles: string[]; service: string | null; service_id: number | null; last_login: string | null }

const ROLES_PERSONNEL = ["admin_ti", "admission", "medecin", "infirmier", "stocks", "direction", "rprp"];
const VIDE = { username: "", email: "", first_name: "", last_name: "", roles: [] as string[], service: "" };

function FormulaireCompte({ initial, edition, fermer }: {
  initial: typeof VIDE; edition?: Compte; fermer: () => void;
}) {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [f, setF] = useState(initial);
  const services = useQuery({ queryKey: ["services"], queryFn: () => lire<Service[]>("/services/") });
  const enregistrer = useMutation({
    mutationFn: () => {
      const service = f.service ? Number(f.service) : null;
      return edition
        ? modifier(`/comptes/${edition.id}/`, { first_name: f.first_name, last_name: f.last_name, roles: f.roles, service })
        : envoyer("/comptes/", { ...f, service });
    },
    onSuccess: () => {
      notifier(edition ? t("commun.enregistre") : t("comptes.invitationEnvoyee", { courriel: f.email }));
      void qc.invalidateQueries({ queryKey: ["comptes"] });
      fermer();
    },
  });
  const basculerRole = (r: string) =>
    setF({ ...f, roles: f.roles.includes(r) ? f.roles.filter((x) => x !== r) : [...f.roles, r] });
  const clinique = f.roles.includes("medecin") || f.roles.includes("infirmier");
  const soumettre = (e: FormEvent) => { e.preventDefault(); enregistrer.mutate(); };

  return (
    <Dialog open onClose={fermer} fullWidth maxWidth="sm">
      <form onSubmit={soumettre}>
        <DialogTitle>{edition ? t("comptes.modifier", { nom: edition.username }) : t("comptes.inviter")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            {!edition && <Alert severity="info">{t("comptes.invitationExplication")}</Alert>}
            <ErreurAlerte erreur={enregistrer.error} />
            {!edition && (
              <TextField label={t("comptes.utilisateur")} value={f.username} required helperText={t("comptes.aideUtilisateur")}
                         onChange={(e) => setF({ ...f, username: e.target.value.toLowerCase() })} />
            )}
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField label={t("patients.champs.prenom")} value={f.first_name} required fullWidth
                         onChange={(e) => setF({ ...f, first_name: e.target.value })} />
              <TextField label={t("patients.champs.nom")} value={f.last_name} required fullWidth
                         onChange={(e) => setF({ ...f, last_name: e.target.value })} />
            </Stack>
            {!edition && (
              <TextField type="email" label={t("patients.champs.courriel")} value={f.email} required
                         onChange={(e) => setF({ ...f, email: e.target.value })} />
            )}
            <FormGroup>
              <FormLabel component="legend">{t("comptes.roles")}</FormLabel>
              {ROLES_PERSONNEL.map((r) => (
                <FormControlLabel key={r} label={t(`roles.${r}`)}
                                  control={<Checkbox checked={f.roles.includes(r)} onChange={() => basculerRole(r)} />} />
              ))}
            </FormGroup>
            {clinique && <Alert severity="warning">{t("comptes.serviceClinique")}</Alert>}
            <TextField select label={t("lits.service")} value={f.service} onChange={(e) => setF({ ...f, service: e.target.value })}>
              <MenuItem value="">—</MenuItem>
              {services.data?.map((s) => <MenuItem key={s.id} value={String(s.id)}>{s.nom}</MenuItem>)}
            </TextField>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={fermer}>{t("commun.annuler")}</Button>
          <Button type="submit" variant="contained" disabled={enregistrer.isPending || f.roles.length === 0}>
            {edition ? t("commun.enregistrer") : t("comptes.envoyerInvitation")}
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

function Actions({ compte, moiId }: { compte: Compte; moiId?: number }) {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [ancre, setAncre] = useState<HTMLElement | null>(null);
  const [edition, setEdition] = useState(false);
  const operation = useMutation({
    mutationFn: (op: string) => envoyer<{ detail?: string }>(`/comptes/${compte.id}/${op}/`),
    onSuccess: (r) => { notifier(r?.detail ?? t("commun.enregistre")); void qc.invalidateQueries({ queryKey: ["comptes"] }); },
    onError: (e) => notifier((e as Error).message, "error"),
  });
  if (compte.id === moiId) return <Chip size="small" label={t("comptes.vous")} />;
  const lancer = (op: string, confirmation?: string) => {
    setAncre(null);
    if (!confirmation || window.confirm(confirmation)) operation.mutate(op);
  };
  return (
    <>
      <Button size="small" onClick={(e) => setAncre(e.currentTarget)} aria-haspopup="menu">{t("commun.actions")}</Button>
      <Menu anchorEl={ancre} open={!!ancre} onClose={() => setAncre(null)}>
        {!compte.roles.includes("patient") && <MenuItem onClick={() => { setAncre(null); setEdition(true); }}>{t("comptes.modifierRoles")}</MenuItem>}
        {!compte.roles.includes("patient") && <MenuItem onClick={() => lancer("renvoyer-invitation")}>{t("comptes.renvoyer")}</MenuItem>}
        <MenuItem onClick={() => lancer("reinitialiser-2fa", t("comptes.confirmer2fa", { nom: compte.username }))}>
          {t("comptes.reinitialiser2fa")}
        </MenuItem>
        <MenuItem onClick={() => lancer(compte.is_active ? "desactiver" : "reactiver",
          compte.is_active ? t("comptes.confirmerDesactivation", { nom: compte.username }) : undefined)}>
          {compte.is_active ? t("comptes.desactiver") : t("comptes.reactiver")}
        </MenuItem>
      </Menu>
      {edition && (
        <FormulaireCompte edition={compte} fermer={() => setEdition(false)} initial={{
          username: compte.username, email: compte.email, first_name: compte.first_name, last_name: compte.last_name,
          roles: compte.roles.filter((r) => r !== "patient"), service: compte.service_id ? String(compte.service_id) : "" }} />
      )}
    </>
  );
}

export default function Comptes() {
  const { t } = useTranslation();
  const { moi } = useMoi();
  const [type, setType] = useState("personnel");
  const [q, setQ] = useState("");
  const [invitation, setInvitation] = useState(false);
  const comptes = useQuery({
    queryKey: ["comptes", type, q],
    queryFn: () => lire<Page<Compte>>(`/comptes/?type=${type}${q ? `&q=${encodeURIComponent(q)}` : ""}`),
  });
  return (
    <>
      <Titre action={<Button variant="contained" startIcon={<PersonAddIcon />} onClick={() => setInvitation(true)}>
        {t("comptes.inviter")}</Button>}>{t("comptes.titre")}</Titre>
      <Alert severity="info" sx={{ mb: 2 }}>{t("comptes.explication")}</Alert>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }} sx={{ mb: 2 }}>
        <Tabs value={type} onChange={(_, v) => setType(v)}>
          <Tab value="personnel" label={t("comptes.personnel")} />
          <Tab value="patients" label={t("comptes.patients")} />
        </Tabs>
        <TextField size="small" label={t("commun.rechercher")} value={q} onChange={(e) => setQ(e.target.value)} />
      </Stack>
      <ErreurAlerte erreur={comptes.error} />
      <TableauDonnees legende={t("comptes.titre")} lignes={comptes.data?.results ?? []} cle={(c) => c.id} colonnes={[
        { titre: t("comptes.utilisateur"), rendu: (c) => c.username },
        { titre: t("comptes.nom"), rendu: (c) => `${c.first_name} ${c.last_name}` },
        { titre: t("comptes.roles"), rendu: (c) => c.roles.map((r) => <Chip key={r} size="small" sx={{ mr: 0.5 }} label={t(`roles.${r}`)} />) },
        { titre: t("lits.service"), rendu: (c) => c.service ?? "—" },
        { titre: t("comptes.derniereConnexion"), rendu: (c) => (c.last_login ? dateHeure(c.last_login) : t("comptes.jamais")) },
        { titre: t("champs.statut"), rendu: (c) => <Chip size="small" color={c.is_active ? "success" : "default"}
                                                         label={c.is_active ? t("comptes.actif") : t("comptes.inactif")} /> },
        { titre: t("commun.actions"), rendu: (c) => <Actions compte={c} moiId={moi?.id} /> },
      ]} />
      {invitation && <FormulaireCompte initial={VIDE} fermer={() => setInvitation(false)} />}
    </>
  );
}
