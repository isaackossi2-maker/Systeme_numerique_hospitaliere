import WarningIcon from "@mui/icons-material/Warning";
import {
  Alert, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, Tab, Tabs, TextField,
} from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire, Page } from "../../api/client";
import { useMoi } from "../../auth/moi";
import { date, dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Lot { id: number; numero_lot: string; date_peremption: string | null; quantite: number }
interface Article { id: number; type: string; nom: string; unite: string; seuil_alerte: number; quantite_totale: number | null;
                    sous_seuil: boolean; lots: Lot[] }
interface Mouvement { id: string; cree_le: string; article: string; lot_numero: string; type: string; quantite: number;
                      motif: string; administration: string | null; auteur: string }
interface Alerte { id: number; article_nom: string; quantite_au_declenchement: number; cree_le: string; resolue_le: string | null }

export default function Stocks() {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [onglet, setOnglet] = useState("inventaire");
  const [sousSeuil, setSousSeuil] = useState(false);
  const [dialogue, setDialogue] = useState<null | "reception" | "mouvement">(null);
  const [f, setF] = useState<Record<string, string>>({});
  const articles = useQuery({ queryKey: ["stocks", "articles", sousSeuil],
                              queryFn: () => lire<Page<Article>>(`/stocks/articles/${sousSeuil ? "?sous_seuil=1" : ""}`) });
  const mouvements = useQuery({ queryKey: ["stocks", "mouvements"], queryFn: () => lire<Page<Mouvement>>("/stocks/mouvements/"),
                                enabled: onglet === "mouvements" });
  const alertes = useQuery({ queryKey: ["stocks", "alertes"], queryFn: () => lire<Page<Alerte>>("/stocks/alertes/") });
  const ouvertes = (alertes.data?.results ?? []).filter((a) => !a.resolue_le);

  const soumettre = useMutation({
    mutationFn: () => dialogue === "reception"
      ? envoyer("/stocks/articles/recevoir/", { article: Number(f.article), numero_lot: f.numero_lot, quantite: Number(f.quantite),
                                                date_peremption: f.date_peremption || null })
      : envoyer("/stocks/mouvements/", { lot: Number(f.lot), type: f.type, quantite: Number(f.quantite), motif: f.motif }),
    onSuccess: () => { notifier(t("commun.enregistre")); setDialogue(null); setF({}); void qc.invalidateQueries({ queryKey: ["stocks"] }); },
  });
  const tousLesLots = (articles.data?.results ?? []).flatMap((a) => a.lots.map((l) => ({ ...l, article: a.nom })));
  const champ = (cle: string, props: Record<string, unknown> = {}) => (
    <TextField label={t(`stocks.champs.${cle}`)} value={f[cle] ?? ""} onChange={(e) => setF({ ...f, [cle]: e.target.value })} {...props} />
  );

  return (
    <>
      <Titre action={peut("stocks.ecrire") && (
        <Stack direction="row" spacing={1}>
          <Button variant="contained" onClick={() => setDialogue("reception")}>{t("stocks.reception")}</Button>
          <Button variant="outlined" onClick={() => { setF({ type: "sortie" }); setDialogue("mouvement"); }}>{t("stocks.mouvement")}</Button>
        </Stack>
      )}>{t("stocks.titre")}</Titre>
      {ouvertes.length > 0 && (
        <Alert severity="warning" icon={<WarningIcon />} sx={{ mb: 2 }}>
          {t("stocks.alertesOuvertes", { n: ouvertes.length })} : {ouvertes.map((a) => a.article_nom).join(", ")}
        </Alert>
      )}
      <Tabs value={onglet} onChange={(_, v) => setOnglet(v)} sx={{ mb: 2 }}>
        <Tab value="inventaire" label={t("stocks.inventaire")} />
        <Tab value="mouvements" label={t("stocks.mouvements")} />
        <Tab value="alertes" label={t("stocks.alertes")} />
      </Tabs>
      <ErreurAlerte erreur={articles.error} />
      {onglet === "inventaire" && (
        <>
          <Button size="small" sx={{ mb: 1 }} onClick={() => setSousSeuil(!sousSeuil)}>
            {sousSeuil ? t("stocks.toutAfficher") : t("stocks.sousSeuilSeulement")}
          </Button>
          <TableauDonnees legende={t("stocks.inventaire")} lignes={articles.data?.results ?? []} cle={(a) => a.id} colonnes={[
            { titre: t("stocks.article"), rendu: (a) => a.nom },
            { titre: t("stocks.quantite"), rendu: (a) => `${a.quantite_totale ?? 0} ${a.unite}` },
            { titre: t("stocks.seuil"), rendu: (a) => a.seuil_alerte },
            { titre: t("champs.statut"), rendu: (a) => a.sous_seuil
              ? <Chip size="small" color="warning" icon={<WarningIcon />} label={t("stocks.sousLeSeuil")} />
              : <Chip size="small" color="success" label={t("stocks.ok")} /> },
            { titre: t("stocks.lots"), rendu: (a) => a.lots.map((l) =>
              `${l.numero_lot} (${l.quantite}, ${t("stocks.exp")} ${date(l.date_peremption)})`).join(" · ") || "—" },
          ]} />
        </>
      )}
      {onglet === "mouvements" && (
        <TableauDonnees legende={t("stocks.mouvements")} lignes={mouvements.data?.results ?? []} cle={(m) => m.id} colonnes={[
          { titre: t("stocks.date"), rendu: (m) => dateHeure(m.cree_le) },
          { titre: t("stocks.article"), rendu: (m) => `${m.article} · ${m.lot_numero}` },
          { titre: t("champs.type"), rendu: (m) => t(`stocks.types.${m.type}`) },
          { titre: t("stocks.quantite"), rendu: (m) => (m.quantite > 0 ? `+${m.quantite}` : m.quantite) },
          { titre: t("stocks.motif"), rendu: (m) => (m.administration ? t("stocks.administrationPatient") : m.motif) },
          { titre: t("champs.auteur"), rendu: (m) => m.auteur },
        ]} />
      )}
      {onglet === "alertes" && (
        <TableauDonnees legende={t("stocks.alertes")} lignes={alertes.data?.results ?? []} cle={(a) => a.id} colonnes={[
          { titre: t("stocks.article"), rendu: (a) => a.article_nom },
          { titre: t("stocks.quantite"), rendu: (a) => a.quantite_au_declenchement },
          { titre: t("stocks.declenchee"), rendu: (a) => dateHeure(a.cree_le) },
          { titre: t("stocks.resolue"), rendu: (a) => dateHeure(a.resolue_le) },
        ]} />
      )}
      <Dialog open={!!dialogue} onClose={() => setDialogue(null)} fullWidth maxWidth="sm">
        <DialogTitle>{dialogue === "reception" ? t("stocks.reception") : t("stocks.mouvement")}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <ErreurAlerte erreur={soumettre.error} />
            {dialogue === "reception" ? (
              <>
                {champ("article", { select: true, children: (articles.data?.results ?? []).map((a) =>
                  <MenuItem key={a.id} value={String(a.id)}>{a.nom}</MenuItem>) })}
                {champ("numero_lot")}
                {champ("quantite", { type: "number" })}
                {champ("date_peremption", { type: "date", slotProps: { inputLabel: { shrink: true } } })}
              </>
            ) : (
              <>
                {champ("lot", { select: true, children: tousLesLots.map((l) =>
                  <MenuItem key={l.id} value={String(l.id)}>{l.article} · {l.numero_lot} ({l.quantite})</MenuItem>) })}
                {champ("type", { select: true, children: ["sortie", "ajustement", "peremption"].map((ty) =>
                  <MenuItem key={ty} value={ty}>{t(`stocks.types.${ty}`)}</MenuItem>) })}
                {champ("quantite", { type: "number", helperText: t("stocks.aideQuantite") })}
                {champ("motif")}
              </>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDialogue(null)}>{t("commun.annuler")}</Button>
          <Button variant="contained" onClick={() => soumettre.mutate()} disabled={soumettre.isPending}>{t("commun.enregistrer")}</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
