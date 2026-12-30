import {
  createRootRoute,
  createRoute,
  createRouter,
  redirect,
} from "@tanstack/react-router";
import { MonitorScreen } from "./monitor/MonitorScreen";
import { Broken } from "./ui/Broken";
import { Layout } from "./ui/Layout";
import { NotFound } from "./ui/NotFound";
import { readSearch } from "./vehicles/search";
import { VehiclesScreen } from "./vehicles/VehiclesScreen";

const root = createRootRoute({ component: Layout });
const getParentRoute = () => root;

const routes = [
  createRoute({
    getParentRoute,
    path: "/",
    beforeLoad: () => {
      throw redirect({ to: "/vehicles", replace: true });
    },
  }),
  createRoute({
    getParentRoute,
    path: "/vehicles",
    validateSearch: readSearch,
    component: VehiclesScreen,
  }),
  createRoute({ getParentRoute, path: "/monitor", component: MonitorScreen }),
] as const;

export const router = createRouter({
  routeTree: root.addChildren(routes),
  defaultErrorComponent: Broken,
  defaultNotFoundComponent: NotFound,
});

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}

// Without a reload nobody announces the new screen: the focus goes to its heading. Also when
// what had the focus went away with the change, like the link to the next page.
router.subscribe("onRendered", ({ fromLocation, pathChanged }) => {
  const isFocusLost = document.activeElement === document.body;
  if (fromLocation && (pathChanged || isFocusLost)) {
    document.querySelector("h1")?.focus();
  }
});
