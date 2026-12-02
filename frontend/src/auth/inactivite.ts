/**
 * Déconnexion automatique après 15 minutes d'inactivité (section 3.1).
 * Keycloak applique aussi la règle côté serveur (ssoSessionIdleTimeout = 900 s) :
 * ce minuteur ne fait qu'éviter de laisser un dossier affiché sur un poste partagé.
 */
const DELAI_MS = 15 * 60 * 1000;
const EVENEMENTS = ["mousemove", "keydown", "pointerdown", "scroll", "touchstart"] as const;

export function surveillerInactivite(surExpiration: () => void, delaiMs = DELAI_MS): () => void {
  let minuteur = window.setTimeout(surExpiration, delaiMs);
  const reinitialiser = () => {
    window.clearTimeout(minuteur);
    minuteur = window.setTimeout(surExpiration, delaiMs);
  };
  EVENEMENTS.forEach((e) => window.addEventListener(e, reinitialiser, { passive: true }));
  return () => {
    window.clearTimeout(minuteur);
    EVENEMENTS.forEach((e) => window.removeEventListener(e, reinitialiser));
  };
}
