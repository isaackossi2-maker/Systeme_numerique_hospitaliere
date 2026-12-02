import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";
import fr from "./fr.json";

// Français par défaut, anglais disponible ; toutes les chaînes sont externalisées (section 6).
let langue = "fr";
try {
  langue = localStorage.getItem("langue") ?? "fr";
} catch {
  /* stockage indisponible : on garde le français */
}

void i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr }, en: { translation: en } },
  lng: langue,
  fallbackLng: "fr",
  interpolation: { escapeValue: false }, // React échappe déjà le texte (protection XSS)
});

export default i18n;
