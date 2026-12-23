"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, FileCheck2, GitCompare, Lock, Mail, ScanLine, ShieldCheck, Sparkles, User as UserIcon } from "lucide-react";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

const HIGHLIGHTS = [
  {
    icon: ScanLine,
    title: "Multi-Format OCR & Parsing",
    desc: "Digital PDFs, Mushak-6.3 VAT scans, PNG/JPG/TIFF, Excel workbooks & CSV ledgers.",
  },
  {
    icon: ShieldCheck,
    title: "Deterministic Financial Validation",
    desc: "Exact Decimal math checks for line items, VAT, totals, currency & duplicates.",
  },
  {
    icon: GitCompare,
    title: "PDF-to-PDF & PDF-to-Excel Verification",
    desc: "Automated reconciliation with field-level mismatch & missing record reports.",
  },
];

export default function LoginPage() {
  const router = useRouter();
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else {
        await register(email, fullName, password);
      }
      router.replace("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left Brand Showcase */}
      <div className="relative hidden flex-col justify-between overflow-hidden bg-gradient-to-br from-slate-950 via-slate-900 to-blue-950 p-12 text-white lg:flex">
        <div className="pointer-events-none absolute -right-24 -top-24 h-96 w-96 rounded-full bg-blue-600/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-10 h-80 w-80 rounded-full bg-emerald-500/15 blur-3xl" />

        <div className="relative flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-indigo-600 shadow-lg">
            <FileCheck2 className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="text-lg font-bold tracking-tight">Smart Invoice AI</div>
            <div className="text-xs text-slate-400">Enterprise Document Intelligence</div>
          </div>
        </div>

        <div className="relative space-y-8">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-medium text-blue-200">
              <Sparkles className="h-3.5 w-3.5 text-emerald-300" />
              Powered by OCR, AI Extraction &amp; PostgreSQL
            </div>
            <h2 className="text-4xl font-bold leading-tight tracking-tight">
              Automate financial document processing with confidence.
            </h2>
            <p className="max-w-md text-sm leading-relaxed text-slate-300">
              Eliminate manual invoice entry, catch calculation discrepancies instantly, and reconcile PDFs against accounting spreadsheets in seconds.
            </p>
          </div>

          <div className="space-y-4">
            {HIGHLIGHTS.map((h) => {
              const Icon = h.icon;
              return (
                <div
                  key={h.title}
                  className="flex items-start gap-3.5 rounded-xl border border-white/10 bg-white/5 p-4 backdrop-blur-xs"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-500/20 text-blue-300">
                    <Icon className="h-4 w-4" />
                  </div>
                  <div>
                    <div className="text-sm font-semibold text-white">{h.title}</div>
                    <p className="mt-0.5 text-xs text-slate-400">{h.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="relative flex items-center gap-4 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Role-Based Access Control
          </span>
          <span className="inline-flex items-center gap-1.5">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Immutable Audit Trail
          </span>
        </div>
      </div>

      {/* Right Auth Form */}
      <div className="flex items-center justify-center bg-slate-50 p-6 sm:p-10">
        <div className="w-full max-w-md space-y-6">
          <div className="flex flex-col items-center text-center lg:hidden">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-gradient-to-br from-blue-600 to-indigo-600 text-white shadow-md">
              <FileCheck2 className="h-6 w-6" />
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">Smart Invoice AI</h1>
            <p className="mt-1 text-sm text-slate-500">Document Intelligence, Financial Validation &amp; Cross-Verification</p>
          </div>

          <Card className="overflow-hidden border-slate-200/80 shadow-xl shadow-slate-200/50">
            <div className="h-1.5 w-full bg-gradient-to-r from-blue-600 via-indigo-500 to-emerald-500" />
            <CardHeader className="pb-4 pt-6">
              <div className="mb-3 inline-flex w-full rounded-lg border border-slate-200 bg-slate-50 p-1 text-xs font-medium">
                <button
                  type="button"
                  onClick={() => {
                    setMode("login");
                    setError(null);
                  }}
                  className={`flex-1 rounded-md py-1.5 transition-all ${
                    mode === "login" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode("register");
                    setError(null);
                  }}
                  className={`flex-1 rounded-md py-1.5 transition-all ${
                    mode === "register" ? "bg-white text-slate-900 shadow-xs" : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  Create Account
                </button>
              </div>
              <CardTitle className="text-xl font-bold">
                {mode === "login" ? "Welcome back" : "Create your workspace account"}
              </CardTitle>
              <CardDescription>
                {mode === "login"
                  ? "Sign in with your organization credentials to continue."
                  : "Start processing invoices and financial ledgers in seconds."}
              </CardDescription>
            </CardHeader>
            <CardContent className="pb-6">
              <form onSubmit={handleSubmit} className="space-y-4">
                {mode === "register" && (
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-slate-700">Full Name</label>
                    <div className="relative">
                      <UserIcon className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                      <Input
                        required
                        minLength={2}
                        placeholder="Ashikur Rahman"
                        value={fullName}
                        onChange={(e) => setFullName(e.target.value)}
                        className="h-10 pl-9"
                      />
                    </div>
                  </div>
                )}

                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-700">Email Address</label>
                  <div className="relative">
                    <Mail className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                    <Input
                      required
                      type="email"
                      placeholder="name@company.com.bd"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="h-10 pl-9"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-slate-700">Password</label>
                  <div className="relative">
                    <Lock className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                    <Input
                      required
                      type="password"
                      minLength={mode === "register" ? 8 : 1}
                      placeholder="••••••••"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="h-10 pl-9"
                    />
                  </div>
                </div>

                {mode === "register" && (
                  <div className="rounded-lg border border-blue-100 bg-blue-50/70 px-3.5 py-2.5 text-[11px] leading-relaxed text-blue-800">
                    New accounts are created with <strong>Viewer (read-only)</strong> access by default. An{" "}
                    <strong>Admin</strong> can assign Document Reviewer, Finance Manager, or Admin permissions from Settings.
                  </div>
                )}

                {error && (
                  <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs font-medium text-red-700">
                    {error}
                  </div>
                )}

                <Button
                  type="submit"
                  className="h-10 w-full bg-gradient-to-r from-blue-600 to-indigo-600 font-semibold shadow-sm hover:from-blue-500 hover:to-indigo-500"
                  disabled={submitting}
                >
                  {submitting ? "Authenticating..." : mode === "login" ? "Sign in to Workspace" : "Create Account"}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
