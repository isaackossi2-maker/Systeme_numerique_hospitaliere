import { expect, test } from "@playwright/test";

import { seConnecter } from "./connexion";

test("Patient : rendez-vous, résultats publiés, consentements et accès à son dossier", async ({ page }) => {
  await seConnecter(page, "patient.tremblay");
  await expect(page.getByRole("heading", { name: /Bonjour Marie/ })).toBeVisible();

  await page.getByRole("tab", { name: "Résultats" }).click();
  await expect(page.getByText("Seuls les résultats que votre médecin a rendus visibles")).toBeVisible();

  await page.getByRole("tab", { name: "Consentements" }).click();
  const rappels = page.getByRole("checkbox", { name: /rappels de rendez-vous/ });
  const avant = await rappels.isChecked();
  await rappels.click();
  await expect(rappels).toBeChecked({ checked: !avant });     // accordé ou retiré, puis tracé

  await page.getByRole("tab", { name: "Accès à mon dossier" }).click();
  await expect(page.getByRole("columnheader", { name: "Qui" })).toBeVisible();
});
