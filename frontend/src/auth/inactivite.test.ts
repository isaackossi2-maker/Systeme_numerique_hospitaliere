import { surveillerInactivite } from "./inactivite";

describe("déconnexion après inactivité (section 3.1)", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("déconnecte après 15 minutes sans activité", () => {
    const deconnexion = vi.fn();
    const arreter = surveillerInactivite(deconnexion);
    vi.advanceTimersByTime(15 * 60 * 1000 - 1);
    expect(deconnexion).not.toHaveBeenCalled();
    vi.advanceTimersByTime(1);
    expect(deconnexion).toHaveBeenCalledOnce();
    arreter();
  });

  it("toute activité repousse l'échéance", () => {
    const deconnexion = vi.fn();
    const arreter = surveillerInactivite(deconnexion);
    vi.advanceTimersByTime(14 * 60 * 1000);
    window.dispatchEvent(new KeyboardEvent("keydown"));
    vi.advanceTimersByTime(14 * 60 * 1000);
    expect(deconnexion).not.toHaveBeenCalled();
    arreter();
  });
});
