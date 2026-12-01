import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./views.css";
import "./refinements.css";
import "./accessibility.css";
import "./simple.css";
import "./workflows.css";
import "./saul.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
