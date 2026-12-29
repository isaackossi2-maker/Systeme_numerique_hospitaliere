import {
  Alert, Box, Button, Card, CardActions, CardContent, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider,
  MenuItem, Stack, TextField, Typography,
} from "@mui/material";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire, modifier } from "../../api/client";
import { useMoi } from "../../auth/moi";
import { dateHeure, ErreurAlerte, useNotifier } from "../../composants/commun";
import { useRessource } from "./outils";

interface Note {
  id: string; type: string; contenu: string; statut: "brouillon" | "signee"; cree_le: string; modifie_le: string;
  cree_par_id: number; cree_par_nom: string; signee_le: string | null; signee_par_nom: string | null; nb_addenda: number;
}
interface Historique {
  note: Note;
  modifications: { horodatage: string; auteur: string; changements: Record<string, { avant: unknown; apres: unknown }> }[];
  addenda: Note[];
}

function HistoriqueNote({ patientId, note, fermer }: { patientId: string; note: Note; fermer: () => void }) {
  const { t } = useTranslation();
  const h = useQuery({ queryKey: ["historique", note.id],
                       queryFn: () => lire<Historique>(`/patients/${patientId}/notes/${note.id}/historique/`) });
  return (
    <Dialog open onClose={fermer} fullWidth maxWidth="md">
      <DialogTitle>{t("notes.historique")}</DialogTitle>
      <DialogContent>
        <ErreurAlerte erreur={h.error} />
        <Typography variant="subtitle2">{t("notes.versionsBrouillon")}</Typography>
        {h.data?.modifications.length === 0 && <Typography variant="body2">{t("notes.aucuneModif")}</Typography>}
        {h.data?.modifications.map((m) => (
          <Box key={m.horodatage} sx={{ my: 1, p: 1, bgcolor: "grey.50", borderRadius: 1 }}>
            <Typography variant="caption">{dateHeure(m.horodatage)} · {m.auteur}</Typography>
            {Object.entries(m.changements).map(([champ, c]) => (
              <Typography key={champ} variant="body2">
                <strong>{champ}</strong> : <del>{String(c.avant)}</del> → <ins>{String(c.apres)}</ins>
              </Typography>
            ))}
          </Box>
        ))}
        <Divider sx={{ my: 2 }} />
        <Typography variant="subtitle2">{t("notes.addenda")}</Typography>
        {h.data?.addenda.map((a) => (
          <Alert key={a.id} severity="info" sx={{ my: 1 }}>
            <Typography variant="caption">{dateHeure(a.cree_le)} · {a.cree_par_nom}</Typography>
            <Typography sx={{ whiteSpace: "pre-wrap" }}>{a.contenu}</Typography>
          </Alert>
        ))}
      </DialogContent>
      <DialogActions><Button onClick={fermer}>{t("commun.fermer")}</Button></DialogActions>
    </Dialog>
  );
}

export default function Notes({ patientId }: { patientId: string }) {
  const { t } = useTranslation();
  const { peut, moi } = useMoi();
  const notifier = useNotifier();
  const { lignes, creer, invalider } = useRessource<Note>(patientId, "notes");
  const [nouvelle, setNouvelle] = useState({ type: "evolution", contenu: "" });
  const [edition, setEdition] = useState<{ note: Note; texte: string; mode: "brouillon" | "addenda" } | null>(null);
  const [historique, setHistorique] = useState<Note | null>(null);

  const action = useMutation({
    mutationFn: async ({ note, op, texte }: { note: Note; op: "signer" | "modifier" | "addenda"; texte?: string }) => {
      const base = `/patients/${patientId}/notes/${note.id}/`;
      if (op === "signer") return envoyer(`${base}signer/`);
      if (op === "modifier") return modifier(base, { contenu: texte });
      return envoyer(`${base}addenda/`, { contenu: texte });
    },
    onSuccess: () => { notifier(t("commun.enregistre")); setEdition(null); void invalider(); },
    onError: (e) => notifier((e as Error).message, "error"),
  });

  return (
    <Stack spacing={2}>
      {peut("notes.ecrire") && (
        <Card variant="outlined">
          <CardContent>
            <Stack spacing={1}>
              <Typography variant="subtitle1" component="h2">{t("notes.nouvelle")}</Typography>
              <ErreurAlerte erreur={creer.error} />
              <TextField select size="small" label={t("notes.type")} value={nouvelle.type} sx={{ maxWidth: 260 }}
                         onChange={(e) => setNouvelle({ ...nouvelle, type: e.target.value })}>
                {["evolution", "admission", "consultation", "conge"].map((ty) => <MenuItem key={ty} value={ty}>{t(`notes.types.${ty}`)}</MenuItem>)}
              </TextField>
              <TextField label={t("notes.contenu")} multiline minRows={3} value={nouvelle.contenu}
                         onChange={(e) => setNouvelle({ ...nouvelle, contenu: e.target.value })} />
            </Stack>
          </CardContent>
          <CardActions>
            <Button variant="contained" disabled={!nouvelle.contenu.trim() || creer.isPending}
                    onClick={() => creer.mutate(nouvelle, { onSuccess: () => setNouvelle({ type: "evolution", contenu: "" }) })}>
              {t("notes.enregistrerBrouillon")}
            </Button>
          </CardActions>
        </Card>
      )}

      {lignes.map((n) => (
        <Card key={n.id} variant="outlined" component="article">
          <CardContent>
            <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap" }}>
              <Typography sx={{ fontWeight: 600 }}>{t(`notes.types.${n.type}`)}</Typography>
              <Chip size="small" color={n.statut === "signee" ? "success" : "default"} label={t(`notes.statut.${n.statut}`)} />
              {n.nb_addenda > 0 && <Chip size="small" color="info" label={t("notes.nbAddenda", { n: n.nb_addenda })} />}
            </Stack>
            <Typography variant="caption" color="text.secondary">
              {dateHeure(n.cree_le)} · {n.cree_par_nom}
              {n.signee_le && ` · ${t("notes.signeeLe", { date: dateHeure(n.signee_le) })}`}
            </Typography>
            <Typography sx={{ mt: 1, whiteSpace: "pre-wrap" }}>{n.contenu}</Typography>
          </CardContent>
          <CardActions>
            <Button size="small" onClick={() => setHistorique(n)}>{t("notes.historique")}</Button>
            {peut("notes.ecrire") && n.statut === "brouillon" && n.cree_par_id === moi?.id && (
              <>
                <Button size="small" onClick={() => setEdition({ note: n, texte: n.contenu, mode: "brouillon" })}>{t("commun.modifier")}</Button>
                <Button size="small" color="success" onClick={() => {
                  if (window.confirm(t("notes.confirmerSignature"))) action.mutate({ note: n, op: "signer" });
                }}>{t("notes.signer")}</Button>
              </>
            )}
            {peut("notes.ecrire") && n.statut === "signee" && (
              <Button size="small" onClick={() => setEdition({ note: n, texte: "", mode: "addenda" })}>{t("notes.ajouterAddenda")}</Button>
            )}
          </CardActions>
        </Card>
      ))}

      {edition && (
        <Dialog open onClose={() => setEdition(null)} fullWidth maxWidth="sm">
          <DialogTitle>{edition.mode === "addenda" ? t("notes.ajouterAddenda") : t("commun.modifier")}</DialogTitle>
          <DialogContent>
            {edition.mode === "addenda" && <Alert severity="info" sx={{ mb: 2 }}>{t("notes.addendaExplication")}</Alert>}
            <TextField fullWidth multiline minRows={4} label={t("notes.contenu")} value={edition.texte}
                       onChange={(e) => setEdition({ ...edition, texte: e.target.value })} />
          </DialogContent>
          <DialogActions>
            <Button onClick={() => setEdition(null)}>{t("commun.annuler")}</Button>
            <Button variant="contained" disabled={!edition.texte.trim()} onClick={() => action.mutate({
              note: edition.note, op: edition.mode === "addenda" ? "addenda" : "modifier", texte: edition.texte })}>
              {t("commun.enregistrer")}
            </Button>
          </DialogActions>
        </Dialog>
      )}
      {historique && <HistoriqueNote patientId={patientId} note={historique} fermer={() => setHistorique(null)} />}
    </Stack>
  );
}
