import AssignmentIndIcon from "@mui/icons-material/AssignmentInd";
import BedIcon from "@mui/icons-material/Bed";
import EventIcon from "@mui/icons-material/Event";
import GavelIcon from "@mui/icons-material/Gavel";
import Inventory2Icon from "@mui/icons-material/Inventory2";
import LocalHospitalIcon from "@mui/icons-material/LocalHospital";
import LogoutIcon from "@mui/icons-material/Logout";
import ManageAccountsIcon from "@mui/icons-material/ManageAccounts";
import MenuIcon from "@mui/icons-material/Menu";
import PeopleIcon from "@mui/icons-material/People";
import PolicyIcon from "@mui/icons-material/Policy";
import QueryStatsIcon from "@mui/icons-material/QueryStats";
import ReportIcon from "@mui/icons-material/Report";
import WarningIcon from "@mui/icons-material/Warning";
import {
  AppBar, Box, Button, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText, Toolbar, Typography,
  useMediaQuery, useTheme,
} from "@mui/material";
import { ReactNode, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";

import { surveillerInactivite } from "./auth/inactivite";
import { deconnecter } from "./auth/keycloak";
import { useMoi } from "./auth/moi";
import { Chargement, ErreurAlerte } from "./composants/commun";
import Admissions from "./pages/admissions/Admissions";
import Lits from "./pages/admissions/Lits";
import Comptes from "./pages/admin/Comptes";
import JournalAudit from "./pages/admin/JournalAudit";
import BrisDeVerreRevue from "./pages/conformite/BrisDeVerreRevue";
import DemandesRprp from "./pages/conformite/DemandesRprp";
import Incidents from "./pages/conformite/Incidents";
import Dossier from "./pages/dossier/Dossier";
import Patients from "./pages/patients/Patients";
import Inscription from "./pages/portail/Inscription";
import Portail from "./pages/portail/Portail";
import Calendrier from "./pages/rendezvous/Calendrier";
import Teleconsultation from "./pages/rendezvous/Teleconsultation";
import Stocks from "./pages/stocks/Stocks";
import Tableau from "./pages/tableau/Tableau";

interface Entree { chemin: string; cle: string; icone: ReactNode; permissions: string[] }

const MENU: Entree[] = [
  { chemin: "/lits", cle: "menu.lits", icone: <BedIcon />, permissions: ["lits.lire"] },
  { chemin: "/admissions", cle: "menu.admissions", icone: <AssignmentIndIcon />, permissions: ["admissions.lire"] },
  { chemin: "/patients", cle: "menu.patients", icone: <PeopleIcon />, permissions: ["patients.lire"] },
  { chemin: "/rendezvous", cle: "menu.rendezvous", icone: <EventIcon />, permissions: ["rendezvous.lire"] },
  { chemin: "/stocks", cle: "menu.stocks", icone: <Inventory2Icon />, permissions: ["stocks.lire"] },
  { chemin: "/tableau", cle: "menu.tableau", icone: <QueryStatsIcon />, permissions: ["tableau.complet", "tableau.stocks"] },
  { chemin: "/admin/comptes", cle: "menu.comptes", icone: <ManageAccountsIcon />, permissions: ["comptes.gerer"] },
  { chemin: "/audit", cle: "menu.audit", icone: <PolicyIcon />, permissions: ["audit.consulter"] },
  { chemin: "/conformite/bris-de-verre", cle: "menu.brisDeVerre", icone: <WarningIcon />, permissions: ["bris_de_verre.reviser"] },
  { chemin: "/conformite/demandes", cle: "menu.demandes", icone: <GavelIcon />, permissions: ["demandes.traiter"] },
  { chemin: "/conformite/incidents", cle: "menu.incidents", icone: <ReportIcon />, permissions: ["incidents.gerer"] },
  { chemin: "/portail", cle: "menu.portail", icone: <LocalHospitalIcon />, permissions: ["portail.patient"] },
];

const LARGEUR = 250;

export default function App() {
  const { t, i18n } = useTranslation();
  const { moi, peut, isLoading, error } = useMoi();
  const theme = useTheme();
  const mobile = useMediaQuery(theme.breakpoints.down("md"));
  const [menuOuvert, setMenuOuvert] = useState(false);

  // Personnel : déconnexion après 15 min d'inactivité (pas pour les patients).
  const estPersonnel = !!moi && moi.roles.some((r) => r !== "patient");
  useEffect(() => (estPersonnel ? surveillerInactivite(deconnecter) : undefined), [estPersonnel]);

  if (isLoading) return <Chargement />;
  if (error || !moi) return <Box sx={{ p: 3 }}><ErreurAlerte erreur={error ?? t("commun.erreurProfil")} /></Box>;

  const entrees = MENU.filter((e) => peut(...e.permissions));
  const inscription = moi.inscription_a_finaliser;
  const accueil = entrees[0]?.chemin ?? "/aucun-acces";
  const changerLangue = () => {
    const langue = i18n.language === "fr" ? "en" : "fr";
    void i18n.changeLanguage(langue);
    localStorage.setItem("langue", langue);
    document.documentElement.lang = langue === "fr" ? "fr-CA" : "en-CA";
  };

  const menu = (
    <List component="nav" aria-label={t("menu.principal")}>
      {entrees.map((e) => (
        <ListItemButton key={e.chemin} component={NavLink} to={e.chemin} onClick={() => setMenuOuvert(false)}
                        sx={{ "&.active": { bgcolor: "action.selected", fontWeight: 600 } }}>
          <ListItemIcon>{e.icone}</ListItemIcon>
          <ListItemText primary={t(e.cle)} />
        </ListItemButton>
      ))}
    </List>
  );

  return (
    <Box sx={{ display: "flex", minHeight: "100vh" }}>
      <a href="#contenu" className="lien-evitement">{t("commun.allerAuContenu")}</a>
      <AppBar position="fixed" sx={{ zIndex: (th) => th.zIndex.drawer + 1 }}>
        <Toolbar sx={{ gap: 1 }}>
          {mobile && (
            <IconButton color="inherit" edge="start" onClick={() => setMenuOuvert(true)} aria-label={t("menu.ouvrir")}>
              <MenuIcon />
            </IconButton>
          )}
          <Typography variant="h6" component="div" sx={{ flexGrow: 1 }} noWrap>{t("app.titre")}</Typography>
          <Typography variant="body2" sx={{ display: { xs: "none", sm: "block" } }}>
            {moi.nom} · {moi.roles.map((r) => t(`roles.${r}`)).join(", ")}
          </Typography>
          <Button color="inherit" onClick={changerLangue} lang={i18n.language === "fr" ? "en" : "fr"}>
            {i18n.language === "fr" ? "English" : "Français"}
          </Button>
          <IconButton color="inherit" onClick={deconnecter} aria-label={t("commun.deconnexion")}><LogoutIcon /></IconButton>
        </Toolbar>
      </AppBar>
      <Drawer variant={mobile ? "temporary" : "permanent"} open={mobile ? menuOuvert : true}
              onClose={() => setMenuOuvert(false)}
              sx={{ width: LARGEUR, flexShrink: 0, "& .MuiDrawer-paper": { width: LARGEUR, boxSizing: "border-box" } }}>
        <Toolbar />
        {menu}
      </Drawer>
      <Box component="main" id="contenu" tabIndex={-1} sx={{ flexGrow: 1, p: { xs: 1.5, sm: 3 }, minWidth: 0 }}>
        <Toolbar />
        {inscription ? <Inscription /> : (
        <Routes>
          <Route path="/" element={<Navigate to={accueil} replace />} />
          <Route path="/lits" element={<Lits />} />
          <Route path="/admissions" element={<Admissions />} />
          <Route path="/patients" element={<Patients />} />
          <Route path="/patients/:id" element={<Dossier />} />
          <Route path="/rendezvous" element={<Calendrier />} />
          <Route path="/stocks" element={<Stocks />} />
          <Route path="/tableau" element={<Tableau />} />
          <Route path="/admin/comptes" element={<Comptes />} />
          <Route path="/audit" element={<JournalAudit />} />
          <Route path="/conformite/bris-de-verre" element={<BrisDeVerreRevue />} />
          <Route path="/conformite/demandes" element={<DemandesRprp />} />
          <Route path="/conformite/incidents" element={<Incidents />} />
          <Route path="/portail/*" element={<Portail />} />
          <Route path="/teleconsultation/:jeton" element={<Teleconsultation />} />
          <Route path="*" element={<Typography>{t("commun.pageIntrouvable")}</Typography>} />
        </Routes>
        )}
      </Box>
    </Box>
  );
}
