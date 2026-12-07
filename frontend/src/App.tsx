import { Component, type ReactNode } from "react";
import { useRoute, type Route } from "./lib/router.ts";
import { SessionProvider, useSession } from "./state/session.tsx";
import { Layout } from "./components/Layout.tsx";
import { ErrorBox, Loading } from "./components/ui.tsx";
import Approvals from "./pages/Approvals.tsx";
import Builder from "./pages/Builder.tsx";
import Dashboard from "./pages/Dashboard.tsx";
import ExecutionDetail from "./pages/ExecutionDetail.tsx";
import Executions from "./pages/Executions.tsx";
import Login from "./pages/Login.tsx";
import Settings from "./pages/Settings.tsx";
import Templates from "./pages/Templates.tsx";
import Workflows from "./pages/Workflows.tsx";

class Boundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };
  static getDerivedStateFromError(error: Error) { return { error }; }
  render() { return this.state.error ? <ErrorBox error={`This page failed to render: ${this.state.error.message}`} /> : this.props.children; }
}

function page(route: Route) {
  switch (route.page) {
    case "workflows": return <Workflows />;
    case "templates": return <Templates />;
    case "builder": return <Builder id={route.id} template={route.template} />;
    case "executions": return <Executions />;
    case "execution": return <ExecutionDetail id={route.id} />;
    case "approvals": return <Approvals />;
    case "settings": return <Settings />;
    default: return <Dashboard />;
  }
}

function Shell() {
  const { user, restoring } = useSession();
  const [route, hash] = useRoute();
  if (restoring) return <Loading />;
  if (!user) return <Login />;
  return <Layout page={route.page}><Boundary key={hash}>{page(route)}</Boundary></Layout>;
}

export default function App() {
  return <SessionProvider><Shell /></SessionProvider>;
}
