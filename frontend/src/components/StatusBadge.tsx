import type { ReactNode } from "react";

export type Tone = "success" | "warning" | "danger" | "info" | "neutral";

const toneClasses: Record<Tone, string> = {
  success: "bg-emerald-50 text-emerald-700",
  warning: "bg-amber-50 text-amber-700",
  danger: "bg-rose-50 text-rose-700",
  info: "bg-brand-50 text-brand-700",
  neutral: "bg-slate-100 text-slate-500",
};

/** One colour per business status, shared by every page. Unknown statuses are neutral. */
const statusTones: Record<string, Tone> = {
  DRAFT: "warning",
  SUBMITTED: "info",
  PENDING: "warning",
  PENDING_INVENTORY: "warning",
  PENDING_APPROVAL: "warning",
  NEEDS_REVIEW: "warning",
  QUEUED: "info",
  UPLOADED: "info",
  PROCESSING: "info",
  ACCEPTED: "success",
  VERIFIED: "success",
  CORRECTED: "success",
  APPROVED: "success",
  CONFIRMED: "success",
  ISSUED: "info",
  PARTIALLY_PAID: "warning",
  PARTIALLY_RECEIVED: "warning",
  PAID: "success",
  RECEIVED: "success",
  INVOICED: "success",
  COMPLETED: "success",
  MATCHED: "success",
  REVIEWED: "success",
  PROCESSED: "success",
  VARIANCE: "warning",
  UNMATCHED: "danger",
  FAILED: "danger",
  REJECTED: "danger",
  VOID: "neutral",
  CANCELLED: "neutral",
  ARCHIVED: "neutral",
};

export function toneForStatus(status: string): Tone {
  return statusTones[status] ?? "neutral";
}

interface StatusBadgeProps {
  children: ReactNode;
  /** Business status used to pick the colour, e.g. "CONFIRMED". */
  status?: string;
  /** Explicit colour; wins over status. */
  tone?: Tone;
}

export default function StatusBadge({ children, status, tone }: StatusBadgeProps) {
  const resolved = tone ?? (status ? toneForStatus(status) : "neutral");
  return (
    <span
      className={`inline-flex items-center whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${toneClasses[resolved]}`}
    >
      {children}
    </span>
  );
}
