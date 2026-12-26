import { useState, type FormEvent } from "react";
import { ApiError, request } from "./api";

type Session = {
  token: string;
  user: { id: number; name: string; email: string; role: "fan" | "admin" };
};

export function Account() {
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [session, setSession] = useState<Session | null>(null);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const signingUp = mode === "signup";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const fields = new FormData(event.currentTarget);
    const credentials = {
      email: String(fields.get("email")).trim(),
      password: String(fields.get("password")),
      ...(signingUp ? { name: String(fields.get("name")).trim() } : {}),
    };
    setPending(true);
    setError("");
    try {
      setSession(await request<Session>(`/api/auth/${mode}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(credentials),
      }));
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "The API is unavailable. Please try again.");
    } finally {
      setPending(false);
    }
  }

  if (session) {
    return (
      <section className="panel account" aria-labelledby="account-title">
        <h2 id="account-title">Signed in</h2>
        <p className="profile-name">{session.user.name}</p>
        <p className="muted">{session.user.email}</p>
        <button className="secondary" onClick={() => {
          setSession(null);
          setMode("login");
        }}>Sign out</button>
      </section>
    );
  }

  return (
    <section className="panel account" aria-labelledby="account-title">
      <h2 id="account-title">{signingUp ? "Create your account" : "Sign in"}</h2>
      <form key={mode} onSubmit={submit} aria-busy={pending}>
        <fieldset disabled={pending}>
          {signingUp && <label>Name<input name="name" autoComplete="name" required maxLength={100} /></label>}
          <label>Email<input name="email" type="email" autoComplete="email" required /></label>
          <label>
            Password
            <input
              name="password" type="password" required maxLength={256}
              minLength={signingUp ? 8 : undefined}
              autoComplete={signingUp ? "new-password" : "current-password"}
              aria-describedby={signingUp ? "password-hint" : undefined}
            />
          </label>
          {signingUp && <p id="password-hint" className="hint">Use at least 8 characters.</p>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" type="submit">
            {pending ? (signingUp ? "Creating account…" : "Signing in…") : (signingUp ? "Create account" : "Sign in")}
          </button>
        </fieldset>
      </form>
      <button className="secondary switch" disabled={pending} onClick={() => {
        setMode(signingUp ? "login" : "signup");
        setError("");
      }}>
        {signingUp ? "Back to sign in" : "Create a fan account"}
      </button>
    </section>
  );
}
