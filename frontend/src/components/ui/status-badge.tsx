import { Badge } from "@/components/ui/badge";

const MAP: Record<string, { label: string; variant: "success" | "warning" | "destructive" | "info" | "secondary" }> = {
  completed: { label: "Completed", variant: "success" },
  valid: { label: "Valid", variant: "success" },
  approved: { label: "Approved", variant: "success" },
  match: { label: "Match", variant: "success" },
  partial_match: { label: "Partial Match", variant: "warning" },
  resolved: { label: "Resolved", variant: "success" },
  needs_review: { label: "Needs Review", variant: "warning" },
  warnings: { label: "Warnings", variant: "warning" },
  warning: { label: "Warning", variant: "warning" },
  pending: { label: "Pending", variant: "secondary" },
  uncertain: { label: "Uncertain", variant: "warning" },
  requires_manual_review: { label: "Manual Review", variant: "warning" },
  missing: { label: "Missing", variant: "warning" },
  processing: { label: "Processing", variant: "info" },
  validating: { label: "Validating", variant: "info" },
  queued: { label: "Queued", variant: "info" },
  uploaded: { label: "Uploaded", variant: "secondary" },
  failed: { label: "Failed", variant: "destructive" },
  errors: { label: "Errors", variant: "destructive" },
  error: { label: "Error", variant: "destructive" },
  mismatch: { label: "Mismatch", variant: "destructive" },
  rejected: { label: "Rejected", variant: "destructive" },
  open: { label: "Open", variant: "destructive" },
  ignored: { label: "Ignored", variant: "secondary" },
  duplicate: { label: "Duplicate", variant: "warning" },
};

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const key = (status || "unknown").toLowerCase();
  const cfg = MAP[key] || { label: status || "Unknown", variant: "secondary" as const };
  return (
    <Badge variant={cfg.variant} className="shrink-0 whitespace-nowrap">
      {cfg.label}
    </Badge>
  );
}
