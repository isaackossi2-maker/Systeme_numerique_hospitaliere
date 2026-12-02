import { expect, test } from "@playwright/test";

/**
 * Inscription d'un NOUVEAU patient, de bout en bout :
 * page « S'inscrire » de Keycloak -> courriel de vérification (intercepté par Mailpit)
 * -> finalisation dans l'application -> portail.
 */
const MAILPIT = process.env.URL_MAILPIT ?? "http://localhost:8025";

test.setTimeout(120_000);

test("Nouveau patient : inscription, vérification du courriel, création du dossier", async ({ page, request }) => {
  const id = Date.now().toString().slice(-6);
  const courriel = `nouveau.${id}@exemple.test`;

  await page.goto("/");
  await page.getByRole("link", { name: /enregistr|inscri/i }).click();
  await page.locator("#username").fill(`patient.${id}`);
  await page.locator("#email").fill(courriel);
  await page.locator("#firstName").fill("Camille");
  await page.locator("#lastName").fill("Essai");
  await page.locator("#password").fill("Inscription-2026!");
  await page.locator("#password-confirm").fill("Inscription-2026!");
  await page.locator("input[type=submit], button[type=submit]").click();

  // Keycloak exige la vérification du courriel : on récupère le lien dans Mailpit.
  await expect(page.getByText(/courriel|e-mail/i).first()).toBeVisible();
  let lien = "";
  await expect(async () => {
    const recherche = await (await request.get(`${MAILPIT}/api/v1/search?query=to:${courriel}`)).json();
    expect(recherche.messages.length).toBeGreaterThan(0);
    const message = await (await request.get(`${MAILPIT}/api/v1/message/${recherche.messages[0].ID}`)).json();
    lien = message.Text.match(/https?:\/\/\S+action-token\S+/)[0];
  }).toPass({ timeout: 20_000 });
  await page.goto(lien);

  // Compte vérifié mais sans rôle : l'application propose de finaliser l'inscription.
  await expect(page.getByRole("heading", { name: "Finaliser votre inscription" })).toBeVisible({ timeout: 45_000 });
  await page.getByRole("tab", { name: "Je suis un nouveau patient" }).click();
  await page.getByLabel(/^Nom/).fill("Essai");
  await page.getByLabel("Prénom").fill("Camille");
  await page.getByLabel("Date de naissance").fill("1992-04-15");
  await page.getByLabel("Numéro d'assurance maladie").fill(`ESSC9204${id.slice(-4)}`);
  await page.getByRole("button", { name: "Créer mon dossier" }).click();

  await expect(page.getByRole("heading", { name: /Bonjour Camille/ })).toBeVisible({ timeout: 45_000 });
});
