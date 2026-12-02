import { ErreurApi } from "./client";

vi.mock("../auth/keycloak", () => ({ jetonValide: async () => "jeton-test" }));

describe("ErreurApi", () => {
  it("affiche le message « detail » de l'API", () => {
    expect(new ErreurApi(409, { detail: "Ce lit vient d'être attribué." }).message).toBe("Ce lit vient d'être attribué.");
  });

  it("résume les erreurs de validation par champ", () => {
    expect(new ErreurApi(400, { nam: ["Format attendu."] }).message).toBe("nam : Format attendu.");
  });

  it("expose le code métier (ex. conflit d'allergie)", () => {
    expect(new ErreurApi(409, { code: "conflit_allergie" }).code).toBe("conflit_allergie");
  });
});

describe("api()", () => {
  it("envoie le jeton et lève ErreurApi sur un 403", async () => {
    const { api } = await import("./client");
    const fetchSimule = vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: "Refusé" }), {
      status: 403, headers: { "Content-Type": "application/json" } }));
    vi.stubGlobal("fetch", fetchSimule);
    await expect(api("/moi/")).rejects.toMatchObject({ statut: 403, message: "Refusé" });
    expect(fetchSimule.mock.calls[0][1].headers.Authorization).toBe("Bearer jeton-test");
    vi.unstubAllGlobals();
  });
});
