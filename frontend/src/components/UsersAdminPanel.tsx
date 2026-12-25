import { useCallback, useEffect, useState } from "react";
import { fetchUsers, updateUserByAdmin } from "../services/authService";
import type { User, UserRole } from "../types/auth";

interface UsersAdminPanelProps {
  currentUserId: string;
}

export function UsersAdminPanel({ currentUserId }: UsersAdminPanelProps) {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchUsers();
      setUsers(res.items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load users.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleRoleChange = async (userId: string, role: UserRole) => {
    setError(null);
    try {
      await updateUserByAdmin(userId, { role });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update role.");
    }
  };

  const handleToggleActive = async (user: User) => {
    setError(null);
    try {
      await updateUserByAdmin(user.id, { is_active: !user.is_active });
      await loadUsers();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update user status.",
      );
    }
  };

  return (
    <section className="card" aria-labelledby="users-admin-heading">
      <div className="card-header">
        <h2 id="users-admin-heading">User &amp; Role Management (Admin)</h2>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => void loadUsers()}
          disabled={loading}
        >
          Refresh
        </button>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {loading && users.length === 0 ? (
        <p className="status-text">Loading users...</p>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Email</th>
                <th>Role</th>
                <th>Status</th>
                <th>Created</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>
                    <strong>{u.email}</strong>
                    {u.id === currentUserId && (
                      <span className="meta"> (you)</span>
                    )}
                  </td>
                  <td>
                    <select
                      className="inline-select"
                      value={u.role}
                      onChange={(e) =>
                        void handleRoleChange(u.id, e.target.value as UserRole)
                      }
                    >
                      <option value="admin">admin</option>
                      <option value="analyst">analyst</option>
                      <option value="viewer">viewer</option>
                    </select>
                  </td>
                  <td>
                    <span
                      className={`pill ${
                        u.is_active ? "pill-ok" : "pill-error"
                      }`}
                    >
                      {u.is_active ? "active" : "inactive"}
                    </span>
                  </td>
                  <td className="meta">
                    {new Date(u.created_at).toLocaleDateString()}
                  </td>
                  <td>
                    <button
                      type="button"
                      className={`btn btn-sm ${
                        u.is_active ? "btn-danger" : "btn-primary"
                      }`}
                      disabled={u.id === currentUserId}
                      onClick={() => void handleToggleActive(u)}
                    >
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
