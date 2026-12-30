import { Box, Card, CardActionArea, CardContent, Chip, FormControl, InputLabel, MenuItem, Select, Typography } from "@mui/material";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import { lire } from "../../api/client";
import { Lit, Service } from "../../api/types";
import { useMoi } from "../../auth/moi";
import { Chargement, ErreurAlerte, Titre } from "../../composants/commun";

/** État des lits par service « en temps réel » : rafraîchi toutes les 15 secondes (section 3.2). */
export default function Lits() {
  const { t } = useTranslation();
  const { peut } = useMoi();
  const navigate = useNavigate();
  const [service, setService] = useState<string>("");
  const services = useQuery({ queryKey: ["services"], queryFn: () => lire<Service[]>("/services/") });
  const lits = useQuery({
    queryKey: ["lits", service],
    queryFn: () => lire<Lit[]>(`/lits/${service ? `?service=${service}` : ""}`),
    refetchInterval: 15_000,
  });

  const parService = new Map<string, Lit[]>();
  (lits.data ?? []).forEach((l) => parService.set(l.service.nom, [...(parService.get(l.service.nom) ?? []), l]));

  return (
    <>
      <Titre action={
        <FormControl size="small" sx={{ minWidth: 220 }}>
          <InputLabel id="filtre-service">{t("lits.service")}</InputLabel>
          <Select labelId="filtre-service" label={t("lits.service")} value={service}
                  onChange={(e) => setService(e.target.value)}>
            <MenuItem value="">{t("commun.tous")}</MenuItem>
            {services.data?.map((s) => <MenuItem key={s.id} value={String(s.id)}>{s.nom}</MenuItem>)}
          </Select>
        </FormControl>
      }>{t("lits.titre")}</Titre>
      <ErreurAlerte erreur={lits.error} />
      {lits.isLoading && <Chargement />}
      {[...parService.entries()].map(([nom, liste]) => {
        const actifs = liste.filter((l) => l.en_service);
        const occupes = actifs.filter((l) => l.occupe).length;
        return (
          <Box key={nom} component="section" aria-labelledby={`service-${nom}`} sx={{ mb: 3 }}>
            <Typography id={`service-${nom}`} variant="h6" component="h2" gutterBottom>
              {nom} — {t("lits.occupation", { occupes, total: actifs.length })}
            </Typography>
            <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: "repeat(auto-fill, minmax(150px, 1fr))" }}>
              {liste.map((lit) => {
                const etat = !lit.en_service ? "horsService" : lit.occupe ? "occupe" : "libre";
                const contenu = (
                  <CardContent sx={{ py: 1.5 }}>
                    <Typography sx={{ fontWeight: 600 }}>{lit.numero}</Typography>
                    <Chip size="small" label={t(`lits.${etat}`)} sx={{ my: 0.5 }}
                          color={etat === "libre" ? "success" : etat === "occupe" ? "primary" : "default"} />
                    <Typography variant="body2" noWrap>
                      {lit.patient ? `${lit.patient.prenom} ${lit.patient.nom}` : " "}
                    </Typography>
                  </CardContent>
                );
                return (
                  <Card key={lit.id} variant="outlined" sx={{ borderLeft: 4, borderLeftColor:
                    etat === "libre" ? "success.main" : etat === "occupe" ? "primary.main" : "grey.400" }}>
                    {lit.patient && peut("notes.lire") ? (
                      <CardActionArea onClick={() => navigate(`/patients/${lit.patient!.id}`)}
                                      aria-label={t("lits.ouvrirDossier", { nom: `${lit.patient.prenom} ${lit.patient.nom}` })}>
                        {contenu}
                      </CardActionArea>
                    ) : contenu}
                  </Card>
                );
              })}
            </Box>
          </Box>
        );
      })}
    </>
  );
}
