"use client";

import React, { useEffect, useState } from "react";
import { KeyRound, Shield, Server, Users as UsersIcon } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { analyticsApi, authApi } from "@/services/api";
import type { AuditLogItem, SystemConfigInfo, User, UserRole } from "@/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/input";
import { formatDateTime } from "@/utils/format";

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const [sys, setSys] = useState<SystemConfigInfo | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwSaving, setPwSaving] = useState(false);
  const [pwNotice, setPwNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role === "admin";
  const isManager = user?.role === "admin" || user?.role === "finance_manager";

  useEffect(() => {
    analyticsApi.system().then(setSys).catch(() => {});
    if (isAdmin) {
      authApi.listUsers().then(setUsers).catch(() => {});
    }
    if (isManager) {
      analyticsApi
        .auditLogs(1, 25)
        .then((r) => setLogs(r.items))
        .catch(() => {});
    }
  }, [isAdmin, isManager]);

  async function handleRoleChange(targetId: number, role: UserRole) {
    setError(null);
    try {
      const updated = await authApi.updateUser(targetId, { role });
      setUsers((prev) => prev.map((u) => (u.id === targetId ? updated : u)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update user role");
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

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings & Administration</h1>
        <p className="text-sm text-slate-500">Runtime architecture, AI/OCR provider status, role-based access, and audit logs.</p>
      </div>

      {error && <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-xs text-red-700">{error}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Current Profile */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-primary" /> Current User Profile
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Name</span>
              <span className="font-medium text-slate-900">{user?.full_name}</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Email</span>
              <span className="font-medium text-slate-900">{user?.email}</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Role</span>
              <Badge variant="info" className="capitalize">
                {user?.role.replace("_", " ")}
              </Badge>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-500">Last Login</span>
              <span className="text-slate-700">{formatDateTime(user?.last_login_at)}</span>
            </div>
            <form onSubmit={handlePasswordChange} className="mt-4 space-y-2.5 border-t border-slate-100 pt-4">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                <KeyRound className="h-3.5 w-3.5 text-primary" /> Change Password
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
              {pwNotice && <p className="text-xs text-emerald-700">{pwNotice}</p>}
              <Button type="submit" size="sm" variant="outline" disabled={pwSaving}>
                {pwSaving ? "Updating..." : "Update Password"}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Runtime Configuration */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Server className="h-4 w-4 text-primary" /> Active Pipeline Configuration
            </CardTitle>
            <CardDescription>Read from environment variables (keys are never exposed)</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-2.5 text-xs">
            {sys ? (
              [
                ["Environment", sys.environment],
                ["Database", sys.database_dialect],
                ["Task Worker", sys.task_backend],
                ["OCR Engine", sys.ocr_engine],
                ["LLM Provider", sys.llm_configured ? `${sys.llm_provider} (${sys.llm_model})` : "Not configured (Heuristic fallback)"],
                ["Embeddings", `${sys.embedding_provider} (${sys.embedding_dim}d)`],
                ["Max Upload", `${sys.max_upload_size_mb} MB`],
                ["Amount Tolerance", `±${sys.amount_tolerance_abs} / ${(sys.amount_tolerance_pct * 100).toFixed(2)}%`],
              ].map(([k, v]) => (
                <div key={k} className="rounded-lg bg-slate-50 p-2.5">
                  <div className="text-slate-500">{k}</div>
                  <div className="mt-0.5 font-semibold text-slate-900">{v}</div>
                </div>
              ))
            ) : (
              <p className="col-span-2 text-slate-400">Loading configuration...</p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Admin User Management */}
      {isAdmin && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UsersIcon className="h-4 w-4 text-primary" /> User & Role Management
            </CardTitle>
            <CardDescription>Assign Admin, Finance Manager, Document Reviewer, or Viewer permissions.</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-sm">
              <thead className="border-y border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Name</th>
                  <th className="px-4 py-2.5">Email</th>
                  <th className="px-4 py-2.5">Role</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="px-4 py-2.5 font-medium text-slate-900">{u.full_name}</td>
                    <td className="px-4 py-2.5 text-slate-600">{u.email}</td>
                    <td className="px-4 py-2.5">
                      <Select
                        disabled={u.id === user?.id}
                        value={u.role}
                        onChange={(e) => handleRoleChange(u.id, e.target.value as UserRole)}
                      >
                        <option value="admin">Admin</option>
                        <option value="finance_manager">Finance Manager</option>
                        <option value="reviewer">Document Reviewer</option>
                        <option value="viewer">Viewer</option>
                      </Select>
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={u.is_active ? "success" : "destructive"}>
                        {u.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-slate-500">{formatDateTime(u.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Audit Logs */}
      {isManager && (
        <Card>
          <CardHeader>
            <CardTitle>Recent Audit Trail</CardTitle>
            <CardDescription>Security and data modification events</CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            <table className="w-full text-left text-xs">
              <thead className="border-y border-slate-200 bg-slate-50 text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Timestamp</th>
                  <th className="px-4 py-2.5">User</th>
                  <th className="px-4 py-2.5">Action</th>
                  <th className="px-4 py-2.5">Entity</th>
                  <th className="px-4 py-2.5">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((l) => (
                  <tr key={l.id}>
                    <td className="px-4 py-2 text-slate-500">{formatDateTime(l.created_at)}</td>
                    <td className="px-4 py-2 font-medium text-slate-800">{l.user_email || "system"}</td>
                    <td className="px-4 py-2 font-mono text-slate-900">{l.action}</td>
                    <td className="px-4 py-2 text-slate-600">
                      {l.entity_type} {l.entity_id ? `#${l.entity_id}` : ""}
                    </td>
                    <td className="px-4 py-2 font-mono text-slate-500">{l.ip_address || "—"}</td>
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
