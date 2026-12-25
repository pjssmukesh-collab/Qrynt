import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { AuthPage } from "../components/AuthPage";
import { BrandLogo } from "../components/ui/BrandLogo";
import { env } from "../config/env";
import { getStoredToken } from "../services/apiClient";
import { fetchCurrentUser } from "../services/authService";
import { fetchHealthStatus } from "../services/healthService";
import type { HealthResponse } from "../types/health";

interface AuthViewProps {
  mode: "login" | "register";
}

export function AuthView({ mode }: AuthViewProps) {
  const navigate = useNavigate();
  const [checkingSession, setCheckingSession] = useState(true);
  const [alreadyAuthenticated, setAlreadyAuthenticated] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthState, setHealthState] = useState<"loading" | "ready" | "error">("loading");

  const checkHealth = useCallback(async () => {
    setHealthState("loading");
    try {
      const result = await fetchHealthStatus();
      setHealth(result);
      setHealthState("ready");
    } catch {
      setHealth(null);
      setHealthState("error");
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setCheckingSession(false);
      return;
    }

    fetchCurrentUser()
      .then(() => setAlreadyAuthenticated(true))
      .catch(() => setAlreadyAuthenticated(false))
      .finally(() => setCheckingSession(false));
  }, []);

  if (checkingSession) {
    return (
      <main className="q-auth-main" style={{ minHeight: "100vh" }}>
        <section className="card" style={{ background: "#fff", color: "#0f172a" }}>
          <p className="status-text">Checking authentication session...</p>
        </section>
      </main>
    );
  }

  if (alreadyAuthenticated) {
    return <Navigate to="/app" replace />;
  }

  const isHealthy = health?.status === "ok";
  const isDbConnected = health?.database.status === "connected";

  return (
    <div className="q-auth-page">
      <aside className="q-auth-aside">
        <div>
          <Link to="/" style={{ textDecoration: "none" }}>
            <BrandLogo size="lg" tone="light" showTagline />
          </Link>

          <div className="q-auth-aside-copy">
            <h1>Turn Your Data Into Decisions.</h1>
            <p>
              Qrynt combines automated schema discovery, non-destructive ETL,
              and Gemini-powered Text-to-SQL inside a read-only validated
              PostgreSQL workspace.
            </p>
          </div>

          <div className="q-auth-preview-card" aria-label="Qrynt AI Analytics Preview">
            <div className="q-preview-prompt">
              <span>&ldquo;Summarize revenue by region for Q4&rdquo;</span>
              <span className="q-preview-chip">Validated SELECT</span>
            </div>
            <div className="q-preview-sql">
              <code>
                <span className="kw">SELECT</span> region,{" "}
                <span className="kw">SUM</span>(total_amount){" "}
                <span className="kw">AS</span> revenue{"\n"}
                <span className="kw">FROM</span> processed.orders_clean{" "}
                <span className="kw">GROUP BY</span> region;
              </code>
            </div>
            <div className="q-auth-preview-kpis">
              <div className="q-auth-preview-kpi">
                <span>SQL Guard</span>
                <strong>Read-Only</strong>
              </div>
              <div className="q-auth-preview-kpi">
                <span>Schema</span>
                <strong>Auto-FK</strong>
              </div>
              <div className="q-auth-preview-kpi">
                <span>Access</span>
                <strong>RBAC</strong>
              </div>
            </div>
          </div>
        </div>

        <div style={{ fontSize: "0.85rem", color: "#94a3b8" }}>
          <Link
            to="/"
            style={{ color: "#c7d2fe", textDecoration: "none", fontWeight: 600 }}
          >
            &larr; Back to Qrynt Home
          </Link>
        </div>
      </aside>

      <main className="q-auth-main">
        <div className="q-auth-main-inner">
          <div className="q-auth-topbar">
            <Link to="/" className="q-nav-link" style={{ fontWeight: 600 }}>
              &larr; Back to Home
            </Link>
            <div className="health-strip" aria-live="polite">
              <span
                className={`pill ${
                  healthState === "loading"
                    ? "pill-warn"
                    : isHealthy
                      ? "pill-ok"
                      : "pill-error"
                }`}
                title={`API: ${env.apiBaseUrl}/health`}
              >
                API:{" "}
                {healthState === "loading"
                  ? "Checking"
                  : isHealthy
                    ? "Healthy"
                    : "Down"}
              </span>
              <span
                className={`pill ${
                  healthState === "loading"
                    ? "pill-warn"
                    : isDbConnected
                      ? "pill-ok"
                      : "pill-error"
                }`}
              >
                PostgreSQL:{" "}
                {healthState === "loading"
                  ? "Checking"
                  : isDbConnected
                    ? "Connected"
                    : "Disconnected"}
              </span>
            </div>
          </div>

          <AuthPage
            initialMode={mode}
            onModeChange={(nextMode) =>
              navigate(nextMode === "login" ? "/login" : "/register", {
                replace: true,
              })
            }
            onAuthenticated={() => navigate("/app", { replace: true })}
          />
        </div>
      </main>
    </div>
  );
}
