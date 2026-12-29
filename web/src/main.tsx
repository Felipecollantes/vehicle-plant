import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { es } from "./texts/es";

const root = document.getElementById("root");
if (!root) {
  throw new Error("index.html has no element with the id root");
}

createRoot(root).render(
  <StrictMode>
    <main>
      <h1>{es.title}</h1>
    </main>
  </StrictMode>,
);
