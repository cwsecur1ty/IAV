import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/wire.css";
import "./styles/app.css";
import { applyInitialTheme } from "./theme";

// No inline script is allowed (CSP script-src 'self'), so the theme is applied here, before the first render.
applyInitialTheme();

const root = document.getElementById("root");
if (root) {
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
