import { Autocomplete, TextField } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { lire, Page } from "../api/client";
import { PatientResume } from "../api/types";

/** Recherche de patient par nom (au moins 2 lettres), avec temporisation des requêtes. */
export default function RecherchePatient({ valeur, surChoix, etiquette }: {
  valeur: PatientResume | null; surChoix: (p: PatientResume | null) => void; etiquette?: string;
}) {
  const { t } = useTranslation();
  const [texte, setTexte] = useState("");
  const [differe, setDiffere] = useState("");
  useEffect(() => {
    const id = window.setTimeout(() => setDiffere(texte.trim()), 300);
    return () => window.clearTimeout(id);
  }, [texte]);
  const resultats = useQuery({
    queryKey: ["recherche-patient", differe],
    queryFn: () => lire<Page<PatientResume>>(`/patients/?q=${encodeURIComponent(differe)}`),
    enabled: differe.length >= 2,
  });
  return (
    <Autocomplete
      options={resultats.data?.results ?? []}
      value={valeur}
      onChange={(_, p) => surChoix(p)}
      onInputChange={(_, v) => setTexte(v)}
      filterOptions={(x) => x}
      isOptionEqualToValue={(a, b) => a.id === b.id}
      getOptionLabel={(p) => `${p.nom.toUpperCase()}, ${p.prenom} (${p.date_naissance})`}
      loading={resultats.isFetching}
      noOptionsText={differe.length < 2 ? t("patients.tapez2") : t("commun.aucun")}
      renderInput={(params) => <TextField {...params} label={etiquette ?? t("patients.rechercher")} />}
    />
  );
}
