import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { router } from "./router";
import { startLanguages } from "./texts/languages";
import "./ui/theme.css";

const root = document.getElementById("root");
if (!root) {
  throw new Error("index.html has no element with the id root");
}

await startLanguages();
createRoot(root).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
);
