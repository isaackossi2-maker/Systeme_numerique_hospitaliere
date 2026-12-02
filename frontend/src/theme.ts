import { createTheme } from "@mui/material/styles";
import { frFR as frCore } from "@mui/material/locale";

// Couleurs choisies pour un contraste d'au moins 4,5:1 sur blanc (WCAG 2.1 AA).
export const theme = createTheme(
  {
    palette: {
      primary: { main: "#0b3c52" },
      secondary: { main: "#0e6b59" },
      error: { main: "#b3261e" },
      warning: { main: "#8a5300" },
      background: { default: "#f5f7f9" },
    },
    shape: { borderRadius: 8 },
    typography: { fontFamily: "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif" },
    components: {
      MuiButton: { defaultProps: { disableElevation: true } },
      // Focus toujours visible au clavier (WCAG 2.4.7).
      MuiButtonBase: { styleOverrides: { root: { "&.Mui-focusVisible": { outline: "3px solid #f2a900" } } } },
    },
  },
  frCore,
);
