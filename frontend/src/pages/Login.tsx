import { useState, type FormEvent } from "react";
import { API_URL, useSession } from "../state/session.tsx";
import { ErrorBox, useAction } from "../components/ui.tsx";

export default function Login() {
  const { login, notice } = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const action = useAction();
  function submit(e: FormEvent) {
    e.preventDefault();
    void action.run(() => login(email, password));
  }
  return (
    <div className="flex min-h-full items-center justify-center bg-slate-900 p-4">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-3 p-6">
        <h1 className="text-xl font-semibold">Sign in to FlowPilot</h1>
        <p className="text-sm text-slate-500">AI business workflow automation</p>
        <ErrorBox error={action.error ?? notice} />
        <label className="label">Email<input className="input" type="email" required autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="label">Password<input className="input" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <button className="btn btn-primary w-full" disabled={action.busy}>{action.busy ? "Signing in…" : "Sign in"}</button>
        <p className="text-xs text-slate-400">API: {API_URL}</p>
      </form>
    </div>
  );
}
