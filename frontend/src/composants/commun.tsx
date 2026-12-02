import {
  Alert, Box, CircularProgress, Paper, Snackbar, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  Typography,
} from "@mui/material";
import { createContext, ReactNode, useCallback, useContext, useState } from "react";
import { useTranslation } from "react-i18next";

export function Titre({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 2, mb: 2, flexWrap: "wrap" }}>
      <Typography variant="h5" component="h1">{children}</Typography>
      {action}
    </Box>
  );
}

export function Chargement() {
  const { t } = useTranslation();
  return (
    <Box role="status" sx={{ display: "flex", justifyContent: "center", p: 4 }}>
      <CircularProgress aria-label={t("commun.chargement")} />
    </Box>
  );
}

export function ErreurAlerte({ erreur }: { erreur: unknown }) {
  if (!erreur) return null;
  return <Alert severity="error" sx={{ mb: 2 }}>{erreur instanceof Error ? erreur.message : String(erreur)}</Alert>;
}

export interface Colonne<T> {
  titre: string;
  rendu: (ligne: T) => ReactNode;
}

/** Tableau accessible : en-têtes <th scope="col">, légende pour les lecteurs d'écran. */
export function TableauDonnees<T>({ lignes, colonnes, legende, cle, vide }: {
  lignes: T[]; colonnes: Colonne<T>[]; legende: string; cle: (l: T) => string | number; vide?: string;
}) {
  const { t } = useTranslation();
  return (
    <TableContainer component={Paper} variant="outlined">
      <Table size="small">
        <caption style={{ captionSide: "top", position: "absolute", left: -10000 }}>{legende}</caption>
        <TableHead>
          <TableRow>{colonnes.map((c) => <TableCell key={c.titre} scope="col">{c.titre}</TableCell>)}</TableRow>
        </TableHead>
        <TableBody>
          {lignes.length === 0 && (
            <TableRow><TableCell colSpan={colonnes.length}>{vide ?? t("commun.aucun")}</TableCell></TableRow>
          )}
          {lignes.map((l) => (
            <TableRow key={cle(l)} hover>
              {colonnes.map((c) => <TableCell key={c.titre}>{c.rendu(l)}</TableCell>)}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export const dateHeure = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString("fr-CA", { dateStyle: "medium", timeStyle: "short" }) : "—";
export const date = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString("fr-CA") : "—");

/** Message de confirmation (« Enregistré ») annoncé aux lecteurs d'écran. */
const ContexteNotif = createContext<(m: string, gravite?: "success" | "error" | "warning") => void>(() => {});
export function FournisseurNotification({ children }: { children: ReactNode }) {
  const [notif, setNotif] = useState<{ m: string; g: "success" | "error" | "warning" } | null>(null);
  const notifier = useCallback((m: string, g: "success" | "error" | "warning" = "success") => setNotif({ m, g }), []);
  return (
    <ContexteNotif.Provider value={notifier}>
      {children}
      <Snackbar open={!!notif} autoHideDuration={5000} onClose={() => setNotif(null)}
                anchorOrigin={{ vertical: "bottom", horizontal: "center" }}>
        <Alert severity={notif?.g ?? "success"} onClose={() => setNotif(null)} variant="filled">{notif?.m}</Alert>
      </Snackbar>
    </ContexteNotif.Provider>
  );
}
export const useNotifier = () => useContext(ContexteNotif);
