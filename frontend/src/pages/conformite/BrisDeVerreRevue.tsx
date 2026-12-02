import { Button, Chip, Stack, Switch, FormControlLabel } from "@mui/material";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { envoyer, lire, Page } from "../../api/client";
import { dateHeure, ErreurAlerte, TableauDonnees, Titre, useNotifier } from "../../composants/commun";

interface Acces { id: string; clinicien_nom: string; patient_nom: string; justification: string; debut: string; expire_le: string;
                  actif: boolean; decision: string; revise_par_nom: string | null; revise_le: string | null }

/** Revue hebdomadaire des accès d'urgence par le RPRP (section 5.2). */
export default function BrisDeVerreRevue() {
  const { t } = useTranslation();
  const notifier = useNotifier();
  const qc = useQueryClient();
  const [aReviser, setAReviser] = useState(true);
  const liste = useQuery({ queryKey: ["bris", aReviser], queryFn: () => lire<Page<Acces>>(`/bris-de-verre/${aReviser ? "?a_reviser=1" : ""}`) });
  const reviser = useMutation({
    mutationFn: ({ id, decision }: { id: string; decision: string }) => {
      const commentaire = decision === "injustifie" ? window.prompt(t("bris.commentaire")) ?? "" : "";
      return envoyer(`/bris-de-verre/${id}/reviser/`, { decision, commentaire });
    },
    onSuccess: () => { notifier(t("commun.enregistre")); void qc.invalidateQueries({ queryKey: ["bris"] }); },
  });
  return (
    <>
      <Titre action={<FormControlLabel control={<Switch checked={aReviser} onChange={(e) => setAReviser(e.target.checked)} />}
                                       label={t("bris.aReviserSeulement")} />}>{t("bris.titre")}</Titre>
      <ErreurAlerte erreur={liste.error ?? reviser.error} />
      <TableauDonnees legende={t("bris.titre")} lignes={liste.data?.results ?? []} cle={(a) => a.id} colonnes={[
        { titre: t("bris.quand"), rendu: (a) => dateHeure(a.debut) },
        { titre: t("bris.clinicien"), rendu: (a) => a.clinicien_nom },
        { titre: t("patients.patient"), rendu: (a) => a.patient_nom },
        { titre: t("dossier.justification"), rendu: (a) => a.justification },
        { titre: t("champs.statut"), rendu: (a) => a.decision
          ? <Chip size="small" color={a.decision === "justifie" ? "success" : "error"} label={t(`bris.decisions.${a.decision}`)} />
          : <Chip size="small" color={a.actif ? "warning" : "default"} label={a.actif ? t("bris.actif") : t("bris.expire")} /> },
        { titre: t("commun.actions"), rendu: (a) => !a.decision && (
          <Stack direction="row" spacing={1}>
            <Button size="small" color="success" onClick={() => reviser.mutate({ id: a.id, decision: "justifie" })}>{t("bris.decisions.justifie")}</Button>
            <Button size="small" color="error" onClick={() => reviser.mutate({ id: a.id, decision: "injustifie" })}>{t("bris.decisions.injustifie")}</Button>
          </Stack>
        ) },
      ]} />
    </>
  );
}
