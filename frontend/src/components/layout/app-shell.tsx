"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  FileCheck2,
  FileSpreadsheet,
  Files,
  GitCompare,
  LayoutDashboard,
  LogOut,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  UploadCloud,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { getPermissions, ROLE_BADGE_CLASS, ROLE_LABELS } from "@/lib/permissions";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";

const NAV_GROUPS = [
  {
    label: "Workspace",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
      { href: "/upload", label: "Upload Documents", icon: UploadCloud },
      { href: "/documents", label: "All Documents", icon: Files },
      { href: "/search", label: "Document Search", icon: Search },
    ],
  },
  {
    label: "Finance & Audit",
    items: [
      { href: "/invoices", label: "Extracted Invoices", icon: FileSpreadsheet },
      { href: "/validation", label: "Validation & Review", icon: AlertTriangle },
      { href: "/verification", label: "Cross Verification", icon: GitCompare },
    ],
  },
  {
    label: "Operations",
    items: [
      { href: "/jobs", label: "Processing Jobs", icon: Activity },
      { href: "/analytics", label: "Analytics & Reports", icon: BarChart3 },
      { href: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const ALL_NAV = NAV_GROUPS.flatMap((g) => g.items);

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, loading, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) {
      router.replace("/login");
    }
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex items-center gap-3 rounded-xl border border-slate-200 bg-white px-5 py-3 text-sm text-slate-600 shadow-sm">
          <div className="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
          Loading Smart Invoice AI...
        </div>
      </div>
    );
  }

  const perms = getPermissions(user.role);
  const currentNav = ALL_NAV.find((i) => pathname === i.href || pathname.startsWith(`${i.href}/`));
  const visibleGroups = NAV_GROUPS.map((g) => ({
    ...g,
    items: g.items.filter((item) => (item.href === "/upload" ? perms.uploadDocuments : true)),
  })).filter((g) => g.items.length > 0);

  return (
    <div className="flex min-h-screen bg-slate-50/80">
      {/* Mobile backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/40 backdrop-blur-xs lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-200/90 bg-white shadow-sm transition-transform lg:static lg:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200/80 px-5">
          <Link href="/dashboard" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-sm ring-1 ring-blue-500/20">
              <FileCheck2 className="h-4 w-4" />
            </div>
            <div className="leading-tight">
              <div className="text-sm font-bold tracking-tight text-slate-900">Smart Invoice AI</div>
              <div className="text-[11px] font-medium text-slate-500">Document Intelligence</div>
            </div>
          </Link>
          <button
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {visibleGroups.map((group) => (
            <div key={group.label} className="space-y-1">
              <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                {group.label}
              </div>
              {group.items.map((item) => {
                const Icon = item.icon;
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-all",
                      active
                        ? "bg-gradient-to-r from-blue-600 to-indigo-600 text-white shadow-sm"
                        : "text-slate-600 hover:bg-slate-100/90 hover:text-slate-900"
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0 transition-colors",
                        active ? "text-white" : "text-slate-400 group-hover:text-slate-700"
                      )}
                    />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="border-t border-slate-200/80 p-3.5">
          <div className="flex items-center gap-2.5 rounded-xl border border-slate-200/70 bg-slate-50/80 p-2.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-slate-800 to-blue-900 text-xs font-bold text-white shadow-xs">
              {user.full_name.slice(0, 2).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-slate-900">{user.full_name}</div>
              <div className="mt-0.5 flex items-center gap-1 text-[11px] text-slate-500">
                <ShieldCheck className="h-3 w-3 text-emerald-600" />
                {ROLE_LABELS[user.role] || user.role}
              </div>
            </div>
            <Button
              variant="ghost"
              size="icon"
              title="Sign out"
              onClick={logout}
              className="h-7 w-7 text-slate-400 hover:bg-red-50 hover:text-red-600"
            >
              <LogOut className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-slate-200/80 bg-white/85 px-4 backdrop-blur-md lg:px-8">
          <div className="flex items-center gap-3">
            <button
              className="rounded-md p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
              onClick={() => setMobileOpen(true)}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-slate-800">{currentNav?.label || "Workspace"}</span>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <span
              className={cn(
                "hidden items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold md:inline-flex",
                ROLE_BADGE_CLASS[user.role]
              )}
            >
              <ShieldCheck className="h-3 w-3" />
              {ROLE_LABELS[user.role]}
            </span>
            <Link
              href="/search"
              className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-1.5 text-xs text-slate-500 transition-colors hover:border-slate-300 hover:bg-white sm:flex"
            >
              <Search className="h-3.5 w-3.5 text-slate-400" />
              Quick search documents...
            </Link>
            {perms.uploadDocuments && (
              <Link href="/upload">
                <Button size="sm" className="bg-gradient-to-r from-blue-600 to-indigo-600 shadow-sm hover:from-blue-500 hover:to-indigo-500">
                  <UploadCloud className="h-3.5 w-3.5" />
                  Upload
                </Button>
              </Link>
            )}
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1440px] flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
