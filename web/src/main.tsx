import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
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

// A failure is seen at once: nothing tries again on its own, nor waits for the network.
const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: false, networkMode: "always" } },
});

await startLanguages();
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
