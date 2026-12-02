import { expect, test } from "@playwright/test";

import { seConnecter } from "./connexion";

test.describe("Un parcours par rôle", () => {
  test("Agent d'admission : voit l'état des lits et les admissions", async ({ page }) => {
    await seConnecter(page, "admission");
    await expect(page.getByRole("heading", { name: "État des lits" })).toBeVisible();
    await page.getByRole("link", { name: "Admissions" }).click();
    await expect(page.getByRole("button", { name: "Admettre un patient" })).toBeVisible();
    // Moindre privilège : pas de menu clinique ni de tableau de bord.
    await expect(page.getByRole("link", { name: "Tableau de bord" })).toHaveCount(0);
  });

  test("Médecin : ouvre le dossier d'un de ses patients et voit l'alerte d'allergie", async ({ page }) => {
    await seConnecter(page, "dr.martin");
    await page.getByRole("link", { name: "Patients" }).click();
    await page.getByRole("link", { name: "TREMBLAY" }).click();
    await expect(page.getByText(/Allergie : pénicilline V/)).toBeVisible();
    await page.getByRole("tab", { name: "Prescriptions" }).click();
    await page.getByLabel("Médicament").fill("Pénicilline");
    await page.getByRole("option", { name: /Pénicilline V/ }).click();
    await expect(page.getByRole("alert")).toContainText("Conflit avec une allergie connue");
  });

  test("Médecin d'un autre service : refus, puis bris de verre tracé", async ({ page }) => {
    await seConnecter(page, "dre.lefebvre");
    await page.getByRole("link", { name: "Patients" }).click();
    await page.getByRole("tab", { name: "Rechercher un patient" }).click();
    await page.getByLabel("Nom ou prénom").fill("Tremblay");
    await page.getByRole("button", { name: "Rechercher" }).click();
    await page.getByRole("link", { name: "TREMBLAY" }).click();
    await expect(page.getByText("Vous n'avez pas de lien de soins avec ce patient")).toBeVisible();
    await page.getByLabel("Justification").fill("Arrêt cardiorespiratoire, équipe de réanimation appelée.");
    await page.getByRole("button", { name: /accès d'urgence/ }).click();
    await expect(page.getByText(/Accès d'urgence en cours/)).toBeVisible();
  });

  test("Infirmière : consulte le dossier et les stocks en lecture", async ({ page }) => {
    await seConnecter(page, "inf.roy");
    await page.getByRole("link", { name: "Stocks" }).click();
    await expect(page.getByRole("heading", { name: "Gestion des stocks" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Réception" })).toHaveCount(0);
  });

  test("Gestionnaire des stocks : voit l'inventaire et peut recevoir", async ({ page }) => {
    await seConnecter(page, "stocks");
    await page.getByRole("link", { name: "Stocks" }).click();
    await expect(page.getByRole("button", { name: "Réception" })).toBeVisible();
  });

  test("Direction : tableau de bord agrégé et export CSV", async ({ page }) => {
    await seConnecter(page, "direction");
    await page.getByRole("link", { name: "Tableau de bord" }).click();
    await expect(page.getByText("Taux d'occupation des lits")).toBeVisible();
    const telechargement = page.waitForEvent("download");
    await page.getByRole("button", { name: "Exporter en CSV" }).click();
    expect((await telechargement).suggestedFilename()).toMatch(/^indicateurs_.*\.csv$/);
  });

  test("Administrateur TI : comptes et journal d'audit, sans accès clinique", async ({ page }) => {
    await seConnecter(page, "admin.ti");
    await page.getByRole("link", { name: "Journal d'audit" }).click();
    await expect(page.getByRole("heading", { name: "Journal d'audit" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Patients" })).toHaveCount(0);
  });

  test("Responsable vie privée : revue des accès d'urgence", async ({ page }) => {
    await seConnecter(page, "rprp");
    await page.getByRole("link", { name: "Accès d'urgence" }).click();
    await expect(page.getByRole("heading", { name: "Revue des accès d'urgence" })).toBeVisible();
  });
});
