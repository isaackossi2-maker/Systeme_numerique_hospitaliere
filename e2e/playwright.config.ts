import { defineConfig, devices } from "@playwright/test";

/**
 * Tests de bout en bout (section 10.3) : au moins un parcours complet par rôle,
 * de la connexion à l'action principale. Exécutés en préproduction par le pipeline,
 * ou en local contre docker-compose :  URL_APP=http://localhost:5180 npx playwright test
 */
export default defineConfig({
  testDir: "./tests",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  workers: 1,                 // les parcours partagent des données de démonstration
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.URL_APP ?? "http://localhost:5180",
    locale: "fr-CA",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "ordinateur", use: { ...devices["Desktop Chrome"] } },
    { name: "telephone", use: { ...devices["Pixel 7"] }, testMatch: /portail/ },   // version mobile (PWA)
  ],
});
