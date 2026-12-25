import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";
import * as apiClient from "../services/apiClient";
import * as authService from "../services/authService";
import * as healthService from "../services/healthService";
import type { User } from "../types/auth";

const mockUser: User = {
  id: "u-1",
  email: "analyst@qrynt.io",
  role: "analyst",
  is_active: true,
  created_at: "2026-12-25T00:00:00Z",
};

describe("Public Landing Page and React Router Integration", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(apiClient, "getStoredToken").mockReturnValue(null);
    vi.spyOn(apiClient, "onUnauthorized").mockReturnValue(() => {});
    vi.spyOn(healthService, "fetchHealthStatus").mockResolvedValue({
      status: "ok",
      app_name: "Qrynt",
      version: "1.0.0",
      environment: "test",
      timestamp: "2026-12-25T00:00:00Z",
      database: { status: "connected", dialect: "postgresql", detail: "ok" },
    });
  });

  it("renders public LandingPage at / with navbar, hero, features, and interactive showcase", () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(
      screen.getByText(/Turn raw datasets into/i),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Login" })[0]).toHaveAttribute(
      "href",
      "/login",
    );
    expect(
      screen.getAllByRole("link", { name: "Get Started" })[0],
    ).toHaveAttribute("href", "/register");

    // Interactive product preview tabs
    fireEvent.click(screen.getByRole("tab", { name: "Schema Explorer" }));
    expect(
      screen.getByText("Cross-table foreign key relationship detection"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "ETL Studio" }));
    expect(
      screen.getByText("Non-Destructive ETL Pipeline"),
    ).toBeInTheDocument();

    // Mobile drawer toggle
    const mobileToggle = screen.getByRole("button", {
      name: "Toggle navigation menu",
    });
    expect(mobileToggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(mobileToggle);
    expect(mobileToggle).toHaveAttribute("aria-expanded", "true");
  });

  it("renders Login at /login and Register at /register", async () => {
    const { unmount } = render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText("Welcome Back")).toBeInTheDocument();
      expect(screen.getByText("Turn Your Data Into Decisions.")).toBeInTheDocument();
    });
    unmount();

    render(
      <MemoryRouter initialEntries={["/register"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText("Create Your Account")).toBeInTheDocument();
      expect(
        screen.getByText("Password must be between 8 and 128 characters."),
      ).toBeInTheDocument();
    });
  });

  it("supports password visibility toggle, registration with role selection, and redirects authenticated users", async () => {
    const registerSpy = vi.spyOn(authService, "registerUser").mockResolvedValue({
      access_token: "new-jwt",
      token_type: "bearer",
      expires_in: 7200,
      user: { ...mockUser, role: "viewer" },
    });
    vi.spyOn(apiClient, "apiRequest").mockResolvedValue({
      status: 200,
      data: { total: 0, items: [] },
    });

    const { unmount } = render(
      <MemoryRouter initialEntries={["/register"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Create Your Account")).toBeInTheDocument();
    });

    const passwordInput = screen.getByPlaceholderText("Minimum 8 characters");
    expect(passwordInput).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(passwordInput).toHaveAttribute("type", "text");

    fireEvent.change(screen.getByPlaceholderText("analyst@company.com"), {
      target: { value: "viewer@qrynt.io" },
    });
    fireEvent.change(passwordInput, {
      target: { value: "securepass123" },
    });
    fireEvent.change(screen.getByRole("combobox"), {
      target: { value: "viewer" },
    });

    // After registration, HomePage checks getStoredToken/fetchCurrentUser
    vi.spyOn(apiClient, "getStoredToken").mockReturnValue("new-jwt");
    vi.spyOn(authService, "fetchCurrentUser").mockResolvedValue({
      ...mockUser,
      role: "viewer",
    });

    fireEvent.click(screen.getByRole("button", { name: "Create Account" }));

    await waitFor(() => {
      expect(registerSpy).toHaveBeenCalledWith(
        "viewer@qrynt.io",
        "securepass123",
        "viewer",
      );
      expect(
        screen.getByRole("heading", { name: "Dashboard Overview" }),
      ).toBeInTheDocument();
    });
    unmount();

    // Already authenticated user visiting /login should redirect to /app
    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Dashboard Overview" }),
      ).toBeInTheDocument();
    });
  });

  it("redirects authenticated /register visits to /app and supports login redirect", async () => {
    vi.spyOn(apiClient, "getStoredToken").mockReturnValue("valid-jwt");
    vi.spyOn(authService, "fetchCurrentUser").mockResolvedValue(mockUser);
    vi.spyOn(apiClient, "apiRequest").mockResolvedValue({
      status: 200,
      data: { total: 0, items: [] },
    });

    const { unmount } = render(
      <MemoryRouter initialEntries={["/register"]}>
        <AppRoutes />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Dashboard Overview" }),
      ).toBeInTheDocument();
    });
    unmount();

    // Unauthenticated login flow -> /app
    let token: string | null = null;
    vi.spyOn(apiClient, "getStoredToken").mockImplementation(() => token);
    const loginSpy = vi.spyOn(authService, "loginUser").mockImplementation(async () => {
      token = "logged-in-jwt";
      return {
        access_token: "logged-in-jwt",
        token_type: "bearer",
        expires_in: 7200,
        user: mockUser,
      };
    });

    render(
      <MemoryRouter initialEntries={["/login"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Welcome Back")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByPlaceholderText("analyst@company.com"), {
      target: { value: "analyst@qrynt.io" },
    });
    fireEvent.change(screen.getByPlaceholderText("••••••••"), {
      target: { value: "password123" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign In" }));

    await waitFor(() => {
      expect(loginSpy).toHaveBeenCalledWith("analyst@qrynt.io", "password123");
      expect(
        screen.getByRole("heading", { name: "Dashboard Overview" }),
      ).toBeInTheDocument();
    });
  });

  it("redirects unauthenticated /app visits to /login", async () => {
    render(
      <MemoryRouter initialEntries={["/app"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Welcome Back")).toBeInTheDocument();
    });
  });

  it("allows authenticated users to access /app and logs out back to /login", async () => {
    let token: string | null = "valid-jwt";
    vi.spyOn(apiClient, "getStoredToken").mockImplementation(() => token);
    vi.spyOn(authService, "fetchCurrentUser").mockResolvedValue(mockUser);
    const logoutSpy = vi.spyOn(authService, "logoutUser").mockImplementation(() => {
      token = null;
    });
    vi.spyOn(apiClient, "apiRequest").mockResolvedValue({
      status: 200,
      data: { total: 0, items: [] },
    });

    render(
      <MemoryRouter initialEntries={["/app"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: "Dashboard Overview" }),
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Sign Out" }));
    expect(logoutSpy).toHaveBeenCalledTimes(1);

    await waitFor(() => {
      expect(screen.getByText("Welcome Back")).toBeInTheDocument();
    });
  });
});
