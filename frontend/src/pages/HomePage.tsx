import { useCallback, useEffect, useState } from "react";
import { AiAnalystPanel } from "../components/AiAnalystPanel";
import { AuthPage } from "../components/AuthPage";
import { DashboardOverviewPanel } from "../components/DashboardOverviewPanel";
import { DatabaseConnectionPanel } from "../components/DatabaseConnectionPanel";
import { DatasetsPanel } from "../components/DatasetsPanel";
import { EtlJobsListPanel } from "../components/EtlJobsListPanel";
import { EtlStudioPanel } from "../components/EtlStudioPanel";
import { FileUploadPanel } from "../components/FileUploadPanel";
import { ImportJobsPanel } from "../components/ImportJobsPanel";
import { QueryHistoryPanel } from "../components/QueryHistoryPanel";
import { SchemaExplorerPanel } from "../components/SchemaExplorerPanel";
import { SettingsPanel } from "../components/SettingsPanel";
import { Sidebar, type NavSection } from "../components/Sidebar";
import { TextToSqlPanel } from "../components/TextToSqlPanel";
import { UsersAdminPanel } from "../components/UsersAdminPanel";
import { env } from "../config/env";
import { getStoredToken, onUnauthorized } from "../services/apiClient";
import { fetchCurrentUser, logoutUser } from "../services/authService";
import { fetchHealthStatus } from "../services/healthService";
import type { User } from "../types/auth";
import type { EtlExecuteResponse } from "../types/etl";
import type { HealthResponse } from "../types/health";
import type { UploadImportResponse } from "../types/ingestion";

type LoadState = "loading" | "ready" | "error";

const SECTION_TITLES: Record<NavSection, string> = {
  dashboard: "Dashboard Overview",
  datasets: "Datasets & File Upload",
  schema: "Schema Explorer",
  databases: "Database Connections",
  analyst: "AI Data Analyst",
  text2sql: "Text-to-SQL",
  history: "Query History",
  etl: "ETL & Import Jobs",
  settings: "Settings",
  users: "User Management",
};

export function HomePage() {
  const [state, setState] = useState<LoadState>("loading");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [user, setUser] = useState<User | null>(null);
  const [authChecking, setAuthChecking] = useState(true);

  const [activeSection, setActiveSection] = useState<NavSection>("dashboard");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [refreshToken, setRefreshToken] = useState(0);

  const checkHealth = useCallback(async () => {
    setState("loading");
    setErrorMessage(null);
    try {
      const result = await fetchHealthStatus();
      setHealth(result);
      setState("ready");
    } catch (err) {
      setHealth(null);
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to reach the Qrynt backend.",
      );
      setState("error");
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  useEffect(() => {
    const unsubscribe = onUnauthorized(() => {
      setUser(null);
    });

    const token = getStoredToken();
    if (!token) {
      setAuthChecking(false);
      return unsubscribe;
    }

    fetchCurrentUser()
      .then((me) => setUser(me))
      .catch(() => setUser(null))
      .finally(() => setAuthChecking(false));

    return unsubscribe;
  }, []);

  const handleAuthenticated = (authenticatedUser: User) => {
    setUser(authenticatedUser);
    setActiveSection("dashboard");
    setRefreshToken((prev) => prev + 1);
  };

  const handleLogout = () => {
    logoutUser();
    setUser(null);
  };

  const handleImportComplete = (_result: UploadImportResponse) => {
    setRefreshToken((prev) => prev + 1);
  };

  const handleEtlComplete = (_result: EtlExecuteResponse) => {
    setRefreshToken((prev) => prev + 1);
  };

  const isHealthy = health?.status === "ok";
  const isDbConnected = health?.database.status === "connected";
  const canWrite = user?.role === "admin" || user?.role === "analyst";
  const isAdmin = user?.role === "admin";

  if (authChecking) {
    return (
      <main className="container">
        <section className="card">
          <p className="status-text">Checking authentication session...</p>
        </section>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="container">
        <header className="hero">
          <div className="hero-top">
            <div>
              <span className="badge">v1.0.0 &middot; Qrynt Analytics</span>
              <h1>Qrynt</h1>
              <p className="subtitle">
                AI-powered data intelligence platform with secure role-based
                access and PostgreSQL analytics.
              </p>
            </div>
            <div className="health-strip" aria-live="polite">
              <span
                className={`pill ${
                  state === "loading"
                    ? "pill-warn"
                    : isHealthy
                      ? "pill-ok"
                      : "pill-error"
                }`}
              >
                API:{" "}
                {state === "loading"
                  ? "Checking"
                  : isHealthy
                    ? "Healthy"
                    : "Down"}
              </span>
              <span
                className={`pill ${
                  state === "loading"
                    ? "pill-warn"
                    : isDbConnected
                      ? "pill-ok"
                      : "pill-error"
                }`}
              >
                PostgreSQL:{" "}
                {state === "loading"
                  ? "Checking"
                  : isDbConnected
                    ? "Connected"
                    : "Disconnected"}
              </span>
            </div>
          </div>
          {state === "error" && errorMessage && (
            <div className="alert alert-error">
              <strong>Backend unreachable:</strong> {errorMessage} (check{" "}
              <code>{env.apiBaseUrl}</code>)
            </div>
          )}
        </header>
        <AuthPage onAuthenticated={handleAuthenticated} />
      </main>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar
        user={user}
        activeSection={activeSection}
        mobileOpen={mobileNavOpen}
        onSelectSection={setActiveSection}
        onCloseMobile={() => setMobileNavOpen(false)}
        onLogout={handleLogout}
      />

      <div className="main-wrapper">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-secondary btn-sm mobile-menu-btn"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
            >
              &#9776; Menu
            </button>
            <h1 className="topbar-title">{SECTION_TITLES[activeSection]}</h1>
          </div>

          <div className="health-strip" aria-live="polite">
            <span
              className={`pill ${
                state === "loading"
                  ? "pill-warn"
                  : isHealthy
                    ? "pill-ok"
                    : "pill-error"
              }`}
              title={`API: ${env.apiBaseUrl}/health`}
            >
              API:{" "}
              {state === "loading"
                ? "Checking"
                : isHealthy
                  ? "Healthy"
                  : "Down"}
            </span>
            <span
              className={`pill ${
                state === "loading"
                  ? "pill-warn"
                  : isDbConnected
                    ? "pill-ok"
                    : "pill-error"
              }`}
            >
              PostgreSQL:{" "}
              {state === "loading"
                ? "Checking"
                : isDbConnected
                  ? "Connected"
                  : "Disconnected"}
            </span>
          </div>
        </header>

        <main className="main-content">
          {state === "error" && errorMessage && (
            <div className="alert alert-error" style={{ marginBottom: "1rem" }}>
              <strong>Backend unreachable:</strong> {errorMessage} (check{" "}
              <code>{env.apiBaseUrl}</code>)
            </div>
          )}

          {activeSection === "dashboard" && (
            <DashboardOverviewPanel
              user={user}
              refreshToken={refreshToken}
              onNavigate={setActiveSection}
            />
          )}

          {activeSection === "datasets" && (
            <div className="panel-stack">
              {canWrite && (
                <FileUploadPanel onImportComplete={handleImportComplete} />
              )}
              <DatasetsPanel
                refreshToken={refreshToken}
                canWrite={canWrite}
                isAdmin={isAdmin}
              />
            </div>
          )}

          {activeSection === "schema" && (
            <SchemaExplorerPanel
              refreshToken={refreshToken}
              canWrite={canWrite}
            />
          )}

          {activeSection === "databases" && canWrite && (
            <DatabaseConnectionPanel onImportComplete={handleImportComplete} />
          )}

          {activeSection === "analyst" && (
            <AiAnalystPanel refreshToken={refreshToken} canWrite={canWrite} />
          )}

          {activeSection === "text2sql" && (
            <TextToSqlPanel refreshToken={refreshToken} />
          )}

          {activeSection === "history" && (
            <QueryHistoryPanel refreshToken={refreshToken} />
          )}

          {activeSection === "etl" && (
            <div className="panel-stack">
              {canWrite && (
                <EtlStudioPanel
                  refreshToken={refreshToken}
                  onProcessComplete={handleEtlComplete}
                />
              )}
              <EtlJobsListPanel refreshToken={refreshToken} />
              <ImportJobsPanel refreshToken={refreshToken} />
            </div>
          )}

          {activeSection === "settings" && (
            <SettingsPanel
              user={user}
              health={health}
              onRefreshHealth={() => void checkHealth()}
            />
          )}

          {activeSection === "users" && isAdmin && (
            <UsersAdminPanel currentUserId={user.id} />
          )}
        </main>
      </div>
    </div>
  );
}
