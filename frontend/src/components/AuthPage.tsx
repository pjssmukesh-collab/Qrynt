import { useEffect, useState, type FormEvent } from "react";
import { loginUser, registerUser } from "../services/authService";
import type { PublicRegisterRole, User } from "../types/auth";

interface AuthPageProps {
  onAuthenticated: (user: User) => void;
  initialMode?: "login" | "register";
  onModeChange?: (mode: "login" | "register") => void;
}

export function AuthPage({
  onAuthenticated,
  initialMode = "login",
  onModeChange,
}: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [role, setRole] = useState<PublicRegisterRole>("analyst");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMode(initialMode);
    setError(null);
  }, [initialMode]);

  const switchMode = (nextMode: "login" | "register") => {
    setMode(nextMode);
    setError(null);
    setShowPassword(false);
    onModeChange?.(nextMode);
  };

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
      <div className="card-header" style={{ marginBottom: "0.4rem" }}>
        <h2 id="auth-heading">
          {mode === "login" ? "Welcome Back" : "Create Your Account"}
        </h2>
      </div>

      <p className="subtitle-sm">
        {mode === "login"
          ? "Sign in to continue to Qrynt."
          : "Register as an Analyst or Viewer to access Qrynt."}
      </p>

      <form className="form-stack" onSubmit={(e) => void handleSubmit(e)}>
        <label className="field">
          <span>Email Address</span>
          <input
            type="email"
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="analyst@company.com"
            required
          />
        </label>

        <label className="field">
          <span>Password</span>
          <div className="q-password-wrap">
            <input
              type={showPassword ? "text" : "password"}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              minLength={mode === "register" ? 8 : 1}
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === "register" ? "Minimum 8 characters" : "••••••••"}
              required
            />
            <button
              type="button"
              className="q-password-toggle"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
          {mode === "register" && (
            <span style={{ fontSize: "0.78rem", color: "#64748b" }}>
              Password must be between 8 and 128 characters.
            </span>
          )}
        </label>

        {mode === "register" && (
          <label className="field">
            <span>Account Role</span>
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

        <button
          type="submit"
          className="btn q-auth-submit"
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
      </form>

      <div className="q-auth-footer-links">
        <span>
          {mode === "login" ? "New to Qrynt? " : "Already have an account? "}
          <button
            type="button"
            className="q-auth-link-btn"
            onClick={() => switchMode(mode === "login" ? "register" : "login")}
          >
            {mode === "login" ? "Create an account" : "Sign In"}
          </button>
        </span>
      </div>
    </section>
  );
}
