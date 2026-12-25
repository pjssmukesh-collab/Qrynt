import type { User } from "../types/auth";

export type NavSection =
  | "dashboard"
  | "datasets"
  | "schema"
  | "databases"
  | "analyst"
  | "text2sql"
  | "history"
  | "etl"
  | "settings"
  | "users";

export interface NavItem {
  id: NavSection;
  label: string;
  badge?: string;
  roles: Array<User["role"]>;
}

const NAV_ITEMS: NavItem[] = [
  { id: "dashboard", label: "Dashboard", roles: ["admin", "analyst", "viewer"] },
  { id: "datasets", label: "Datasets", roles: ["admin", "analyst", "viewer"] },
  { id: "schema", label: "Schema Explorer", roles: ["admin", "analyst", "viewer"] },
  { id: "databases", label: "Database Connections", roles: ["admin", "analyst"] },
  { id: "analyst", label: "AI Analyst", roles: ["admin", "analyst", "viewer"] },
  { id: "text2sql", label: "Text-to-SQL", roles: ["admin", "analyst", "viewer"] },
  { id: "history", label: "Query History", roles: ["admin", "analyst", "viewer"] },
  { id: "etl", label: "ETL Jobs", roles: ["admin", "analyst", "viewer"] },
  { id: "settings", label: "Settings", roles: ["admin", "analyst", "viewer"] },
  { id: "users", label: "User Management", badge: "Admin", roles: ["admin"] },
];

interface SidebarProps {
  user: User;
  activeSection: NavSection;
  mobileOpen: boolean;
  onSelectSection: (section: NavSection) => void;
  onCloseMobile: () => void;
  onLogout: () => void;
}

export function Sidebar({
  user,
  activeSection,
  mobileOpen,
  onSelectSection,
  onCloseMobile,
  onLogout,
}: SidebarProps) {
  const visibleItems = NAV_ITEMS.filter((item) => item.roles.includes(user.role));

  return (
    <>
      {mobileOpen && (
        <div
          className="sidebar-backdrop"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}
        aria-label="Primary navigation"
      >
        <div className="sidebar-brand">
          <div>
            <div className="brand-title">Qrynt</div>
            <div className="brand-subtitle">v0.8.0 &middot; Analytics</div>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm mobile-close-btn"
            onClick={onCloseMobile}
            aria-label="Close navigation"
          >
            &times;
          </button>
        </div>

        <nav className="sidebar-nav">
          {visibleItems.map((item) => {
            const isActive = item.id === activeSection;
            return (
              <button
                key={item.id}
                type="button"
                className={`nav-item ${isActive ? "nav-item-active" : ""}`}
                onClick={() => {
                  onSelectSection(item.id);
                  onCloseMobile();
                }}
              >
                <span>{item.label}</span>
                {item.badge && (
                  <span className="pill pill-info">{item.badge}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-user">
            <div className="sidebar-user-email" title={user.email}>
              {user.email}
            </div>
            <span className="pill pill-info">{user.role}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            style={{ width: "100%" }}
            onClick={onLogout}
          >
            Sign Out
          </button>
        </div>
      </aside>
    </>
  );
}
