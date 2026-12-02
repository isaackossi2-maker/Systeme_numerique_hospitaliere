/**
 * Client HTTP de l'API. Ajoute le jeton, transforme les erreurs en ErreurApi.
 * Rappel : masquer un bouton dans l'interface n'est PAS de la sécurité ;
 * l'API revérifie tout. Le front gère simplement bien les 403 et 409.
 */
import { jetonValide } from "../auth/keycloak";

const BASE = import.meta.env.VITE_API_URL ?? "/api";

export class ErreurApi extends Error {
  constructor(
    public statut: number,
    public donnees: Record<string, unknown>,
  ) {
    super(ErreurApi.message(donnees, statut));
  }

  static message(d: Record<string, unknown>, statut: number): string {
    if (typeof d?.detail === "string") return d.detail;
    if (Array.isArray(d?.detail)) return d.detail.join(" ");
    const champs = Object.entries(d ?? {})
      .map(([k, v]) => `${k} : ${Array.isArray(v) ? v.join(" ") : String(v)}`)
      .join(" · ");
    return champs || `Erreur ${statut}`;
  }

  get code(): string | undefined {
    return typeof this.donnees?.code === "string" ? this.donnees.code : undefined;
  }
}

export async function api<T = unknown>(chemin: string, options: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...reste } = options;
  const reponse = await fetch(`${BASE}${chemin}`, {
    ...reste,
    headers: {
      Authorization: `Bearer ${await jetonValide()}`,
      ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
      ...headers,
    },
    body: json !== undefined ? JSON.stringify(json) : reste.body,
  });
  if (reponse.status === 204) return undefined as T;
  const type = reponse.headers.get("Content-Type") ?? "";
  const donnees = type.includes("application/json") ? await reponse.json() : await reponse.text();
  if (!reponse.ok) throw new ErreurApi(reponse.status, typeof donnees === "object" ? donnees : { detail: donnees });
  return donnees as T;
}

export const lire = <T>(chemin: string) => api<T>(chemin);
export const envoyer = <T>(chemin: string, json?: unknown, method = "POST") => api<T>(chemin, { method, json: json ?? {} });
export const modifier = <T>(chemin: string, json: unknown) => envoyer<T>(chemin, json, "PATCH");

/** Téléchargement d'un fichier (CSV, export JSON) avec le jeton. */
export async function telecharger(chemin: string, nomFichier: string): Promise<void> {
  const reponse = await fetch(`${BASE}${chemin}`, { headers: { Authorization: `Bearer ${await jetonValide()}` } });
  if (!reponse.ok) throw new ErreurApi(reponse.status, { detail: `Erreur ${reponse.status}` });
  const url = URL.createObjectURL(await reponse.blob());
  const lien = Object.assign(document.createElement("a"), { href: url, download: nomFichier });
  lien.click();
  URL.revokeObjectURL(url);
}

export interface Page<T> {
  count: number;
  results: T[];
}
