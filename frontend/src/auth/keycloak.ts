/**
 * Connexion OpenID Connect avec Keycloak (section 3.1).
 *
 * - Flux « Authorization Code + PKCE » : le navigateur ne détient aucun secret ;
 *   PKCE empêche qu'un code d'autorisation intercepté soit réutilisé.
 * - Le jeton d'accès vit en MÉMOIRE seulement (jamais dans localStorage, où un
 *   script injecté (XSS) pourrait le lire).
 * - Jeton court (5 min) renouvelé automatiquement tant que l'utilisateur est actif.
 * - Personnel : déconnexion après 15 minutes d'inactivité (voir inactivite.ts).
 */
import Keycloak from "keycloak-js";

// Configuration lue À L'EXÉCUTION (window.__CONFIG__, servi par NGINX depuis des variables
// d'environnement) : la même image Docker fonctionne en dev, en préproduction et en production.
const config = (window as unknown as { __CONFIG__?: Record<string, string> }).__CONFIG__ ?? {};

export const keycloak = new Keycloak({
  url: config.keycloakUrl || import.meta.env.VITE_KEYCLOAK_URL || "http://localhost:8080",
  realm: config.keycloakRealm || import.meta.env.VITE_KEYCLOAK_REALM || "saint-charles",
  clientId: config.keycloakClient || import.meta.env.VITE_KEYCLOAK_CLIENT || "saint-charles-web",
});

export async function demarrerAuthentification(): Promise<void> {
  await keycloak.init({
    onLoad: "login-required",
    pkceMethod: "S256",
    checkLoginIframe: false,
    locale: localStorage.getItem("langue") ?? "fr",
  });
}

/** Renvoie un jeton valide pour au moins 30 secondes (le renouvelle au besoin). */
export async function jetonValide(): Promise<string> {
  try {
    await keycloak.updateToken(30);
  } catch {
    await keycloak.login();
  }
  return keycloak.token as string;
}

export function deconnecter(): void {
  void keycloak.logout({ redirectUri: window.location.origin });
}
