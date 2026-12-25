import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthPage } from "../components/AuthPage";
import { DashboardOverviewPanel } from "../components/DashboardOverviewPanel";
import { DatasetsPanel } from "../components/DatasetsPanel";
import { Sidebar } from "../components/Sidebar";
import type { User } from "../types/auth";

const adminUser: User = {
  id: "u-admin",
  email: "admin@qrynt.io",
  role: "admin",
  is_active: true,
  created_at: "2026-12-25T00:00:00Z",
};

const analystUser: User = {
  id: "u-analyst",
  email: "analyst@qrynt.io",
  role: "analyst",
  is_active: true,
  created_at: "2026-12-25T00:00:00Z",
};

const viewerUser: User = {
  id: "u-viewer",
  email: "viewer@qrynt.io",
  role: "viewer",
  is_active: true,
  created_at: "2026-12-25T00:00:00Z",
};

describe("Sidebar role-based navigation", () => {
  it("shows User Management only to admin and hides Database Connections from viewer", () => {
    const onSelect = vi.fn();
    const { rerender } = render(
      <Sidebar
        user={adminUser}
        activeSection="dashboard"
        mobileOpen={false}
        onSelectSection={onSelect}
        onCloseMobile={vi.fn()}
        onLogout={vi.fn()}
      />,
    );
    expect(screen.getByText("User Management")).toBeInTheDocument();
    expect(screen.getByText("Database Connections")).toBeInTheDocument();

    rerender(
      <Sidebar
        user={analystUser}
        activeSection="dashboard"
        mobileOpen={false}
        onSelectSection={onSelect}
        onCloseMobile={vi.fn()}
        onLogout={vi.fn()}
      />,
    );
    expect(screen.queryByText("User Management")).not.toBeInTheDocument();
    expect(screen.getByText("Database Connections")).toBeInTheDocument();

    rerender(
      <Sidebar
        user={viewerUser}
        activeSection="dashboard"
        mobileOpen={false}
        onSelectSection={onSelect}
        onCloseMobile={vi.fn()}
        onLogout={vi.fn()}
      />,
    );
    expect(screen.queryByText("User Management")).not.toBeInTheDocument();
    expect(screen.queryByText("Database Connections")).not.toBeInTheDocument();
    expect(screen.getByText("AI Analyst")).toBeInTheDocument();
  });
});

describe("AuthPage interactions and error handling", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("toggles between Sign In and Register and displays API error on failed login", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({ detail: "Invalid email or password." }),
      }),
    );

    render(<AuthPage onAuthenticated={vi.fn()} />);

    expect(screen.getByText("Welcome Back")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create an account" }));
    expect(screen.getByText("Create Your Account")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));
    fireEvent.change(screen.getByPlaceholderText("analyst@company.com"), {
      target: { value: "bad@qrynt.io" },
    });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "wrongpass" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(screen.getByText("Invalid email or password.")).toBeInTheDocument();
    });
  });
});

describe("DatasetsPanel search, RBAC, and error handling", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("filters datasets by search query and hides Delete for viewer", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        headers: new Headers({ "content-type": "application/json" }),
        json: async () => ({
          total: 2,
          items: [
            {
              id: "d1",
              name: "Sales 2026",
              source_type: "csv",
              original_filename: "sales.csv",
              sheet_name: null,
              source_table_name: null,
              data_source_id: null,
              parent_dataset_id: null,
              dataset_kind: "raw",
              version: 1,
              target_schema: "ingested",
              target_table_name: "ds_sales_1",
              row_count: 150,
              column_count: 4,
              file_size_bytes: 1024,
              columns_metadata: [],
              status: "completed",
              error_message: null,
              created_at: "2026-12-25T00:00:00Z",
              updated_at: "2026-12-25T00:00:00Z",
            },
            {
              id: "d2",
              name: "Customers",
              source_type: "excel",
              original_filename: "cust.xlsx",
              sheet_name: "Sheet1",
              source_table_name: null,
              data_source_id: null,
              parent_dataset_id: null,
              dataset_kind: "processed",
              version: 1,
              target_schema: "processed",
              target_table_name: "ds_cust_2",
              row_count: 50,
              column_count: 3,
              file_size_bytes: 512,
              columns_metadata: [],
              status: "completed",
              error_message: null,
              created_at: "2026-12-25T00:00:00Z",
              updated_at: "2026-12-25T00:00:00Z",
            },
          ],
        }),
      }),
    );

    render(<DatasetsPanel refreshToken={0} canWrite={false} isAdmin={false} />);

    await waitFor(() => {
      expect(screen.getByText("Sales 2026")).toBeInTheDocument();
      expect(screen.getByText("Customers")).toBeInTheDocument();
    });

    // Viewer must not see Delete buttons
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();

    // Search filters list
    fireEvent.change(screen.getByLabelText("Search datasets"), {
      target: { value: "Sales" },
    });
    expect(screen.getByText("Sales 2026")).toBeInTheDocument();
    expect(screen.queryByText("Customers")).not.toBeInTheDocument();
  });

  it("renders error alert when datasets API fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new Error("Network error")),
    );

    render(<DatasetsPanel refreshToken={0} canWrite={true} isAdmin={false} />);

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Network error");
    });
  });
});

describe("DashboardOverviewPanel real API integration", () => {
  it("displays KPIs from backend APIs and handles quick actions", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/datasets")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            headers: new Headers({ "content-type": "application/json" }),
            json: async () => ({
              total: 1,
              items: [
                {
                  id: "d1",
                  name: "Orders",
                  source_type: "csv",
                  dataset_kind: "raw",
                  row_count: 100,
                  column_count: 5,
                  status: "completed",
                  created_at: "2026-12-25T00:00:00Z",
                },
              ],
            }),
          });
        }
        if (url.endsWith("/data-sources")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            headers: new Headers({ "content-type": "application/json" }),
            json: async () => ({ total: 2, items: [] }),
          });
        }
        if (url.includes("/text2sql/history")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            headers: new Headers({ "content-type": "application/json" }),
            json: async () => ({
              total: 1,
              items: [
                {
                  id: "q1",
                  question: "Total revenue?",
                  generated_sql: "SELECT 1",
                  status: "executed",
                  row_count: 1,
                  execution_time_ms: 12,
                  created_at: "2026-12-25T10:00:00Z",
                },
              ],
            }),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers({ "content-type": "application/json" }),
          json: async () => ({ total: 0, items: [] }),
        });
      }),
    );

    const onNavigate = vi.fn();
    render(
      <DashboardOverviewPanel
        user={analystUser}
        refreshToken={0}
        onNavigate={onNavigate}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("Welcome back, analyst")).toBeInTheDocument();
      expect(screen.getByText("Total revenue?")).toBeInTheDocument();
      expect(screen.getByText("Orders")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Start AI Analysis" }));
    expect(onNavigate).toHaveBeenCalledWith("analyst");
  });
});
