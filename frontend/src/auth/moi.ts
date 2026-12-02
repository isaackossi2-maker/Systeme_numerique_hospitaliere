import { useQuery } from "@tanstack/react-query";

import { lire } from "../api/client";

export interface Moi {
  id: number;
  nom_utilisateur: string;
  nom: string;
  roles: string[];
  service: { id: number; nom: string } | null;
  permissions: string[];
  /** Compte créé sur la page d'inscription mais pas encore relié à un dossier patient. */
  inscription_a_finaliser: boolean;
}

/** Profil et permissions de l'utilisateur connecté (pour adapter l'AFFICHAGE seulement). */
export function useMoi() {
  const requete = useQuery({ queryKey: ["moi"], queryFn: () => lire<Moi>("/moi/"), staleTime: 60_000 });
  const peut = (...permissions: string[]) => permissions.some((p) => requete.data?.permissions.includes(p));
  return { ...requete, moi: requete.data, peut };
}
