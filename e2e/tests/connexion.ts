import { existsSync, readFileSync, writeFileSync } from "node:fs";

import { expect, type Page } from "@playwright/test";
import { authenticator } from "otplib";

/**
 * Connexion par la page Keycloak, 2FA comprise (obligatoire pour le personnel).
 *
 * - Préproduction : les secrets TOTP des comptes de test viennent du pipeline
 *   (variable TOTP_SECRETS, JSON { "dr.martin": "BASE32..." }), jamais versionnés.
 * - Développement local : au tout premier login, Keycloak impose de CONFIGURER la 2FA.
 *   Le test fait comme un humain : il affiche la clé (« Impossible de numériser ? »),
 *   calcule le code, et mémorise la clé dans .secrets-totp.json (ignoré par Git).
 */
const FICHIER = new URL("../.secrets-totp.json", import.meta.url);
const SECRETS: Record<string, string> = {
  ...(existsSync(FICHIER) ? JSON.parse(readFileSync(FICHIER, "utf-8")) : {}),
  ...JSON.parse(process.env.TOTP_SECRETS ?? "{}"),
};
const MOT_DE_PASSE = process.env.MOT_DE_PASSE_DEMO ?? "Demo-Hopital-2026!";

/** Un code TOTP ne sert qu'une fois : on attend le prochain intervalle de 30 s si besoin. */
let dernierCode = "";
async function codeFrais(secret: string): Promise<string> {
  let code = authenticator.generate(secret);
  while (code === dernierCode) {
    await new Promise((r) => setTimeout(r, 1000));
    code = authenticator.generate(secret);
  }
  dernierCode = code;
  return code;
}

export async function seConnecter(page: Page, utilisateur: string) {
  await page.goto("/");
  await page.locator("#username").fill(utilisateur);
  await page.locator("#password").fill(MOT_DE_PASSE);
  await page.locator("#kc-login").click();

  // Repère propre à NOTRE application (la page Keycloak a aussi un en-tête « banner »).
  const application = page.getByRole("button", { name: "Se déconnecter" });
  const saisieOtp = page.locator("#otp");
  const configurationOtp = page.locator("#totp");
  await expect(application.or(saisieOtp).or(configurationOtp)).toBeVisible({ timeout: 15_000 });

  if (await configurationOtp.isVisible()) {
    await page.locator("#mode-manual").click();
    const secret = (await page.locator("#kc-totp-secret-key").innerText()).replace(/\s+/g, "");
    SECRETS[utilisateur] = secret;
    writeFileSync(FICHIER, JSON.stringify(SECRETS, null, 2));
    await configurationOtp.fill(await codeFrais(secret));
    await page.locator("#saveTOTPBtn").click();
  } else if (await saisieOtp.isVisible()) {
    if (!SECRETS[utilisateur]) throw new Error(`Secret TOTP manquant pour ${utilisateur} (TOTP_SECRETS).`);
    await saisieOtp.fill(await codeFrais(SECRETS[utilisateur]));
    await page.locator("#kc-login").click();
  }
  await expect(application).toBeVisible({ timeout: 15_000 });
}
