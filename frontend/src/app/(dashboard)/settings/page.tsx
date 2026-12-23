"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  KeyRound,
  Minus,
  Power,
  Server,
  Shield,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users as UsersIcon,
} from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import {
  getPermissions,
  PERMISSION_MATRIX_ROWS,
  ROLE_BADGE_CLASS,
  ROLE_DESCRIPTIONS,
  ROLE_LABELS,
  ROLE_PERMISSIONS_MAP,
} from "@/lib/permissions";
import { analyticsApi, authApi } from "@/services/api";
import type { AuditLogItem, SystemConfigInfo, User, UserRole } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { PageHero } from "@/components/ui/page-hero";
import { formatDateTime } from "@/utils/format";

const ROLES_ORDER: UserRole[] = ["admin", "finance_manager", "reviewer", "viewer"];

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const perms = getPermissions(user?.role);

  const [sys, setSys] = useState<SystemConfigInfo | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);

  // Password form
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwSaving, setPwSaving] = useState(false);
  const [pwNotice, setPwNotice] = useState<string | null>(null);

  // Admin Create User form
  const [showCreateUser, setShowCreateUser] = useState(false);
  const [newFullName, setNewFullName] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newUserPassword, setNewUserPassword] = useState("");
  const [newRole, setNewRole] = useState<UserRole>("viewer");
  const [creatingUser, setCreatingUser] = useState(false);

  const [busyUserId, setBusyUserId] = useState<number | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (perms.viewSystemConfig) {
      analyticsApi.system().then(setSys).catch(() => {});
    }
    if (perms.manageUsers) {
      authApi.listUsers().then(setUsers).catch(() => {});
    }
    if (perms.viewAuditLogs) {
      analyticsApi
        .auditLogs(1, 25)
        .then((r) => setLogs(r.items))
        .catch(() => {});
    }
  }, [perms.manageUsers, perms.viewAuditLogs, perms.viewSystemConfig]);

  async function handleCreateUser(e: React.FormEvent) {
    e.preventDefault();
    setCreatingUser(true);
    setError(null);
    setNotice(null);
    try {
      const created = await authApi.createUser({
        full_name: newFullName,
        email: newEmail,
        password: newUserPassword,
        role: newRole,
        is_active: true,
      });
      setUsers((prev) => [created, ...prev]);
      setNewFullName("");
      setNewEmail("");
      setNewUserPassword("");
      setNewRole("viewer");
      setShowCreateUser(false);
      setNotice(`Account created for ${created.full_name} (${ROLE_LABELS[created.role]}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user");
    } finally {
      setCreatingUser(false);
    }
  }

  async function handleRoleChange(targetId: number, role: UserRole) {
    setBusyUserId(targetId);
    setError(null);
    setNotice(null);
    try {
      const updated = await authApi.updateUser(targetId, { role });
      setUsers((prev) => prev.map((u) => (u.id === targetId ? updated : u)));
      setNotice(`Updated ${updated.full_name}'s role to ${ROLE_LABELS[updated.role]}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update user role");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleToggleActive(target: User) {
    setBusyUserId(target.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await authApi.updateUser(target.id, { is_active: !target.is_active });
      setUsers((prev) => prev.map((u) => (u.id === target.id ? updated : u)));
      setNotice(`${updated.full_name} is now ${updated.is_active ? "Active" : "Deactivated"}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update user status");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleDeleteUser(target: User) {
    if (!confirm(`Permanently delete user "${target.full_name}" (${target.email})?`)) return;
    setBusyUserId(target.id);
    setError(null);
    setNotice(null);
    try {
      await authApi.deleteUser(target.id);
      setUsers((prev) => prev.filter((u) => u.id !== target.id));
      setNotice(`Deleted user ${target.full_name}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to delete user");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handlePasswordChange(e: React.FormEvent) {
    e.preventDefault();
    setPwSaving(true);
    setError(null);
    setPwNotice(null);
    try {
      await authApi.changePassword(currentPassword, newPassword);
      setPwNotice("Password updated. Redirecting to sign in...");
      setCurrentPassword("");
      setNewPassword("");
      setTimeout(() => {
        logout();
      }, 1200);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to change password");
    } finally {
      setPwSaving(false);
    }
  }

  const currentRole: UserRole = user?.role || "viewer";

  return (
    <div className="space-y-6 pb-6">
      <PageHero
        badge={
          <span className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-0.5 text-xs font-medium text-blue-100">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-300" />
            Role: {ROLE_LABELS[currentRole]} · Role-Based Access Control
          </span>
        }
        title="Settings & Access Governance"
        description="Manage your account security, inspect role-wise permissions, and administer organization users and audit trails."
      />

      {notice && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          {notice}
        </div>
      )}
      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-700">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Current Profile */}
        <Card className="overflow-hidden">
          <div className="h-1 w-full bg-gradient-to-r from-blue-600 to-indigo-500" />
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Shield className="h-4 w-4 text-primary" /> Current User Profile
            </CardTitle>
            <CardDescription>Account identity, assigned role, and password security</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                <div className="text-slate-500">Full Name</div>
                <div className="mt-1 font-semibold text-slate-900">{user?.full_name}</div>
              </div>
              <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                <div className="text-slate-500">Email</div>
                <div className="mt-1 truncate font-semibold text-slate-900">{user?.email}</div>
              </div>
              <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                <div className="text-slate-500">Assigned Role</div>
                <div className="mt-1">
                  <span
                    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${ROLE_BADGE_CLASS[currentRole]}`}
                  >
                    {ROLE_LABELS[currentRole]}
                  </span>
                </div>
              </div>
              <div className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                <div className="text-slate-500">Last Sign-In</div>
                <div className="mt-1 font-medium text-slate-800">{formatDateTime(user?.last_login_at)}</div>
              </div>
            </div>

            <div className="rounded-xl border border-blue-100 bg-blue-50/50 p-3 text-xs leading-relaxed text-slate-700">
              <strong className="text-slate-900">{ROLE_LABELS[currentRole]} Scope:</strong> {ROLE_DESCRIPTIONS[currentRole]}
            </div>

            <form onSubmit={handlePasswordChange} className="space-y-3 border-t border-slate-100 pt-4">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <KeyRound className="h-3.5 w-3.5 text-primary" /> Update Password
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <Input
                  type="password"
                  required
                  placeholder="Current password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
                <Input
                  type="password"
                  required
                  minLength={8}
                  placeholder="New password (min 8 chars)"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
              </div>
              {pwNotice && <p className="text-xs font-medium text-emerald-700">{pwNotice}</p>}
              <Button type="submit" size="sm" variant="outline" disabled={pwSaving}>
                {pwSaving ? "Updating..." : "Update Password"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Right card: Runtime Configuration (Admin/Finance Manager) OR Active Role Capabilities Summary */}
        {perms.viewSystemConfig ? (
          <Card className="overflow-hidden">
            <div className="h-1 w-full bg-gradient-to-r from-emerald-500 to-teal-500" />
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Server className="h-4 w-4 text-emerald-600" /> Active Pipeline Configuration
              </CardTitle>
              <CardDescription>Live runtime parameters (visible to Admin &amp; Finance Manager)</CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-2.5 text-xs">
              {sys ? (
                [
                  ["Environment", sys.environment],
                  ["Database Engine", sys.database_dialect],
                  ["Task Worker", sys.task_backend],
                  ["OCR Engine", sys.ocr_engine],
                  ["LLM Provider", sys.llm_configured ? `${sys.llm_provider} (${sys.llm_model})` : "Heuristic fallback"],
                  ["Embeddings", `${sys.embedding_provider} (${sys.embedding_dim}d)`],
                  ["Max Upload Limit", `${sys.max_upload_size_mb} MB`],
                  ["Amount Tolerance", `±${sys.amount_tolerance_abs} / ${(sys.amount_tolerance_pct * 100).toFixed(2)}%`],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-xl border border-slate-200/70 bg-slate-50/70 p-3">
                    <div className="text-slate-500">{k}</div>
                    <div className="mt-1 truncate font-semibold text-slate-900">{v}</div>
                  </div>
                ))
              ) : (
                <p className="col-span-2 py-8 text-center text-slate-400">Loading configuration...</p>
              )}
            </CardContent>
          </Card>
        ) : (
          <Card className="overflow-hidden">
            <div className="h-1 w-full bg-gradient-to-r from-amber-500 to-orange-500" />
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <ShieldCheck className="h-4 w-4 text-amber-600" /> Your Active Permissions
              </CardTitle>
              <CardDescription>
                Capabilities granted to your current role ({ROLE_LABELS[currentRole]}). Contact an Admin for role changes.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {PERMISSION_MATRIX_ROWS.map((row) => {
                const allowed = perms[row.key];
                return (
                  <div
                    key={row.key}
                    className={`flex items-center justify-between rounded-lg border px-3 py-2 ${
                      allowed ? "border-emerald-200/70 bg-emerald-50/40 text-slate-800" : "border-slate-200/60 bg-slate-50/50 text-slate-400"
                    }`}
                  >
                    <span className="font-medium">{row.label}</span>
                    {allowed ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                        <Check className="h-3 w-3" /> Allowed
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 rounded-full bg-slate-200/70 px-2 py-0.5 text-[10px] font-medium text-slate-500">
                        Restricted
                      </span>
                    )}
                  </div>
                );
              })}
            </CardContent>
          </Card>
        )}
      </div>

      {/* Admin Full User Management CRUD */}
      {perms.manageUsers && (
        <Card className="overflow-hidden">
          <div className="h-1 w-full bg-gradient-to-r from-indigo-600 via-blue-600 to-cyan-500" />
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <UsersIcon className="h-4 w-4 text-primary" /> User &amp; Role Management (Admin CRUD)
              </CardTitle>
              <CardDescription>
                New self-registered users default to <strong>Viewer</strong>. Assign roles, activate/deactivate accounts, create users, or remove accounts.
              </CardDescription>
            </div>
            <Button
              size="sm"
              onClick={() => setShowCreateUser((v) => !v)}
              className="bg-gradient-to-r from-blue-600 to-indigo-600 shadow-sm hover:from-blue-500 hover:to-indigo-500"
            >
              <UserPlus className="h-4 w-4" /> {showCreateUser ? "Cancel" : "Add User"}
            </Button>
          </CardHeader>

          {showCreateUser && (
            <div className="border-y border-slate-200 bg-slate-50/80 px-5 py-4">
              <form onSubmit={handleCreateUser} className="grid grid-cols-1 gap-3 md:grid-cols-5">
                <Input
                  required
                  minLength={2}
                  placeholder="Full Name"
                  value={newFullName}
                  onChange={(e) => setNewFullName(e.target.value)}
                  className="bg-white"
                />
                <Input
                  required
                  type="email"
                  placeholder="Email Address"
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  className="bg-white"
                />
                <Input
                  required
                  type="password"
                  minLength={8}
                  placeholder="Temp Password (8+ chars)"
                  value={newUserPassword}
                  onChange={(e) => setNewUserPassword(e.target.value)}
                  className="bg-white"
                />
                <Select value={newRole} onChange={(e) => setNewRole(e.target.value as UserRole)} className="bg-white">
                  <option value="viewer">Viewer (Default)</option>
                  <option value="reviewer">Document Reviewer</option>
                  <option value="finance_manager">Finance Manager</option>
                  <option value="admin">Admin</option>
                </Select>
                <Button type="submit" disabled={creatingUser}>
                  {creatingUser ? "Creating..." : "Create User"}
                </Button>
              </form>
            </div>
          )}

          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-slate-200 bg-slate-50/80 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Name</th>
                  <th className="px-5 py-3">Email</th>
                  <th className="px-5 py-3">Role</th>
                  <th className="px-5 py-3">Status</th>
                  <th className="px-5 py-3">Created</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => {
                  const isSelf = u.id === user?.id;
                  return (
                    <tr key={u.id} className="hover:bg-slate-50/80">
                      <td className="px-5 py-3 font-semibold text-slate-900">
                        {u.full_name}
                        {isSelf && (
                          <span className="ml-2 rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">
                            You
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-3 text-slate-600">{u.email}</td>
                      <td className="px-5 py-3">
                        <Select
                          disabled={isSelf || busyUserId === u.id}
                          value={u.role}
                          onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                        >
                          <option value="admin">Admin</option>
                          <option value="finance_manager">Finance Manager</option>
                          <option value="reviewer">Document Reviewer</option>
                          <option value="viewer">Viewer</option>
                        </Select>
                      </td>
                      <td className="px-5 py-3">
                        <Badge variant={u.is_active ? "success" : "destructive"}>
                          {u.is_active ? "Active" : "Inactive"}
                        </Badge>
                      </td>
                      <td className="px-5 py-3 text-xs text-slate-500">{formatDateTime(u.created_at)}</td>
                      <td className="px-5 py-3 text-right">
                        {!isSelf ? (
                          <div className="flex items-center justify-end gap-1">
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={busyUserId === u.id}
                              onClick={() => handleToggleActive(u)}
                              className="h-8 text-xs"
                              title={u.is_active ? "Deactivate account" : "Activate account"}
                            >
                              <Power className="h-3.5 w-3.5" /> {u.is_active ? "Disable" : "Enable"}
                            </Button>
                            <Button
                              size="icon"
                              variant="ghost"
                              disabled={busyUserId === u.id}
                              onClick={() => handleDeleteUser(u)}
                              title="Delete user"
                            >
                              <Trash2 className="h-4 w-4 text-red-500" />
                            </Button>
                          </div>
                        ) : (
                          <span className="text-[11px] text-slate-400">Protected</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Role-Wise Access Matrix */}
      <Card className="overflow-hidden">
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="h-4 w-4 text-indigo-600" /> Role-Wise Access Control Matrix
          </CardTitle>
          <CardDescription>
            Strictly enforced on both API endpoints and dashboard UI. New registrations always start as <strong>Viewer</strong>.
          </CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-left text-xs">
            <thead className="border-y border-slate-200 bg-slate-50/80 uppercase text-slate-500">
              <tr>
                <th className="px-5 py-3">Permission / Capability</th>
                {ROLES_ORDER.map((r) => (
                  <th
                    key={r}
                    className={`px-4 py-3 text-center ${r === currentRole ? "bg-blue-50/80 text-blue-800" : ""}`}
                  >
                    <div>{ROLE_LABELS[r]}</div>
                    {r === currentRole && <div className="mt-0.5 text-[9px] font-bold text-blue-600">(Your Role)</div>}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {PERMISSION_MATRIX_ROWS.map((row) => (
                <tr key={row.key} className="hover:bg-slate-50/70">
                  <td className="px-5 py-2.5">
                    <span className="font-medium text-slate-800">{row.label}</span>
                    <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500">
                      {row.category}
                    </span>
                  </td>
                  {ROLES_ORDER.map((r) => {
                    const allowed = ROLE_PERMISSIONS_MAP[r][row.key];
                    return (
                      <td
                        key={r}
                        className={`px-4 py-2.5 text-center ${r === currentRole ? "bg-blue-50/40" : ""}`}
                      >
                        {allowed ? (
                          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
                            <Check className="h-3.5 w-3.5" />
                          </span>
                        ) : (
                          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full bg-slate-100 text-slate-400">
                            <Minus className="h-3 w-3" />
                          </span>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      {/* Audit Logs */}
      {perms.viewAuditLogs && (
        <Card className="overflow-hidden">
          <CardHeader>
            <CardTitle className="text-base">Recent Security &amp; Audit Trail</CardTitle>
            <CardDescription>Immutable log of authentications, uploads, role changes, invoice edits, and deletions</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-y border-slate-200 bg-slate-50/80 uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3">Timestamp</th>
                  <th className="px-5 py-3">User</th>
                  <th className="px-5 py-3">Action</th>
                  <th className="px-5 py-3">Entity</th>
                  <th className="px-5 py-3">IP Address</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50/80">
                    <td className="px-5 py-2.5 text-slate-500">{formatDateTime(l.created_at)}</td>
                    <td className="px-5 py-2.5 font-medium text-slate-800">{l.user_email || "system"}</td>
                    <td className="px-5 py-2.5">
                      <span className="rounded bg-slate-100 px-2 py-0.5 font-mono font-semibold text-slate-800">
                        {l.action}
                      </span>
                    </td>
                    <td className="px-5 py-2.5 text-slate-600">
                      {l.entity_type} {l.entity_id ? `#${l.entity_id}` : ""}
                    </td>
                    <td className="px-5 py-2.5 font-mono text-slate-500">{l.ip_address || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
