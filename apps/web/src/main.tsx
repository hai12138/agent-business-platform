import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { SharedFeedbackHost } from "./ui/SharedFeedback";
import "./styles.css";
import "./ui/foundation.css";
import "./ui/motion.css";
import "./ui/workspaces.css";
import "./ui/responsive.css";

const root = document.getElementById("root");

if (root === null) {
  throw new Error("Missing #root mount point");
}

createRoot(root).render(
  <StrictMode>
    <App />
    <SharedFeedbackHost />
  </StrictMode>,
);
