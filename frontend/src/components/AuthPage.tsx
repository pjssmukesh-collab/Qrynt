import { useState, type FormEvent } from "react";
import { loginUser, registerUser } from "../services/authService";
import type { PublicRegisterRole, User } from "../types/auth";

interface AuthPageProps {
  onAuthenticated: (user: User) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<PublicRegisterRole>("analyst");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res =
        mode === "login"
          ? await loginUser(email.trim(), password)
          : await registerUser(email.trim(), password, role);
      onAuthenticated(res.user);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Authentication failed.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="card auth-card" aria-labelledby="auth-heading">
      <div className="card-header">
        <h2 id="auth-heading">
          {mode === "login" ? "Sign In to Qrynt" : "Create a Qrynt Account"}
        </h2>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => {
            setMode((prev) => (prev === "login" ? "register" : "login"));
            setError(null);
          }}
        >
          {mode === "login" ? "Need an account? Register" : "Have an account? Sign In"}
        </button>
      </div>

      <p className="subtitle-sm">
        {mode === "login"
          ? "Authenticate to access your datasets, database connections, and AI Data Analyst."
          : "Register as an Analyst (upload, ETL, query) or Viewer (read-only queries)."}
      </p>

      <form className="form-stack" onSubmit={(e) => void handleSubmit(e)}>
        <label className="field">
          <span>Email Address</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="analyst@company.com"
            required
          />
        </label>

        <label className="field">
          <span>Password</span>
          <input
            type="password"
            minLength={mode === "register" ? 8 : 1}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={mode === "register" ? "Minimum 8 characters" : "••••••••"}
            required
          />
        </label>

        {mode === "register" && (
          <label className="field">
            <span>Role</span>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as PublicRegisterRole)}
            >
              <option value="analyst">Analyst (Upload, ETL, DBs &amp; AI)</option>
              <option value="viewer">Viewer (Read-only Queries)</option>
            </select>
          </label>
        )}

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <div className="actions-row">
          <button
            type="submit"
            className="btn btn-primary"
            disabled={submitting}
          >
            {submitting
              ? mode === "login"
                ? "Signing In..."
                : "Creating Account..."
              : mode === "login"
                ? "Sign In"
                : "Create Account"}
          </button>
        </div>
      </form>
    </section>
  );
}
