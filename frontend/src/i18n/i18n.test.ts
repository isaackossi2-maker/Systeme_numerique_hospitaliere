/**
 * Section 6 : toutes les chaînes sont externalisées, en français ET en anglais.
 * Ce test lit le code source, trouve chaque t("cle") et vérifie qu'elle existe dans les deux langues.
 */
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

import en from "./en.json";
import fr from "./fr.json";

type Arbre = { [k: string]: string | Arbre };

function cles(arbre: Arbre, prefixe = ""): string[] {
  return Object.entries(arbre).flatMap(([k, v]) =>
    typeof v === "string" ? [`${prefixe}${k}`] : cles(v, `${prefixe}${k}.`));
}

function fichiers(dossier: string): string[] {
  return readdirSync(dossier).flatMap((nom) => {
    const chemin = join(dossier, nom);
    return statSync(chemin).isDirectory() ? fichiers(chemin) : chemin.endsWith(".tsx") ? [chemin] : [];
  });
}

const source = fichiers(join(__dirname, "..")).map((f) => readFileSync(f, "utf-8")).join("\n");
const utilisees = new Set([...source.matchAll(/\bt\("([a-zA-Z0-9_.]+)"/g)].map((m) => m[1]));
// Clés construites dynamiquement dans App.tsx (menu).
[...source.matchAll(/cle: "([a-zA-Z0-9_.]+)"/g)].forEach((m) => utilisees.add(m[1]));

describe("traductions", () => {
  const clesFr = new Set(cles(fr as Arbre));
  const clesEn = new Set(cles(en as Arbre));

  it("chaque clé utilisée existe en français", () => {
    expect([...utilisees].filter((c) => !clesFr.has(c))).toEqual([]);
  });

  it("le français et l'anglais ont exactement les mêmes clés", () => {
    expect([...clesFr].filter((c) => !clesEn.has(c))).toEqual([]);
    expect([...clesEn].filter((c) => !clesFr.has(c))).toEqual([]);
  });

  it("chaque rôle de l'API a un libellé", () => {
    for (const role of ["admin_ti", "admission", "medecin", "infirmier", "stocks", "direction", "patient", "rprp"]) {
      expect(clesFr.has(`roles.${role}`)).toBe(true);
    }
  });
});
