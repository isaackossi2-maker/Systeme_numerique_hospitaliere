import { CssBaseline, ThemeProvider } from "@mui/material";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import { demarrerAuthentification } from "./auth/keycloak";
import { FournisseurNotification } from "./composants/commun";
import "./i18n";
import "./index.css";
import { theme } from "./theme";

const client = new QueryClient({
  defaultOptions: {
    queries: { retry: (n, e: unknown) => n < 2 && ![401, 403, 404].includes((e as { statut?: number })?.statut ?? 0) },
  },
});

demarrerAuthentification().then(() => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <ThemeProvider theme={theme}>
        <CssBaseline />
        <QueryClientProvider client={client}>
          <FournisseurNotification>
            <BrowserRouter>
              <App />
            </BrowserRouter>
          </FournisseurNotification>
        </QueryClientProvider>
      </ThemeProvider>
    </StrictMode>,
  );
});
