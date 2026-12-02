import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { envoyer, lire, Page } from "../../api/client";

/** Liste + création d'une ressource du DME : /patients/<id>/<ressource>/ */
export function useRessource<T>(patientId: string, ressource: string, actif = true) {
  const qc = useQueryClient();
  const cle = ["dossier", patientId, ressource];
  const liste = useQuery({
    queryKey: cle,
    queryFn: () => lire<Page<T>>(`/patients/${patientId}/${ressource}/`),
    enabled: actif,
  });
  const creer = useMutation({
    mutationFn: (donnees: unknown) => envoyer<T>(`/patients/${patientId}/${ressource}/`, donnees),
    onSuccess: () => qc.invalidateQueries({ queryKey: cle }),
  });
  return { liste, creer, lignes: liste.data?.results ?? [], invalider: () => qc.invalidateQueries({ queryKey: cle }) };
}
