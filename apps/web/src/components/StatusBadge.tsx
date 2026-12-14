"use client";

import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  HelpCircle,
  Loader2,
  XCircle,
} from "lucide-react";

type AnyStatus = string;

const STATUS_MAP: Record<
  string,
  { label: string; bg: string; fg: string; border: string; Icon: typeof CheckCircle2 }
> = {
  succeeded: {
    label: "Verified",
    bg: "#ecfdf5",
    fg: "#065f46",
    border: "#a7f3d0",
    Icon: CheckCircle2,
  },
  passed: {
    label: "Passed",
    bg: "#ecfdf5",
    fg: "#065f46",
    border: "#a7f3d0",
    Icon: CheckCircle2,
  },
  partially_verified: {
    label: "Partially verified",
    bg: "#fefce8",
    fg: "#854d0e",
    border: "#fde047",
    Icon: AlertTriangle,
  },
  inconclusive: {
    label: "Inconclusive",
    bg: "#fff7ed",
    fg: "#9a3412",
    border: "#fed7aa",
    Icon: HelpCircle,
  },
  needs_input: {
    label: "Needs input",
    bg: "#eff6ff",
    fg: "#1e40af",
    border: "#bfdbfe",
    Icon: HelpCircle,
  },
  unsupported: {
    label: "Unsupported",
    bg: "#f3f4f6",
    fg: "#374151",
    border: "#d1d5db",
    Icon: Ban,
  },
  not_applicable: {
    label: "Not applicable",
    bg: "#f3f4f6",
    fg: "#4b5563",
    border: "#d1d5db",
    Icon: Ban,
  },
  failed: {
    label: "Failed",
    bg: "#fef2f2",
    fg: "#991b1b",
    border: "#fecaca",
    Icon: XCircle,
  },
  cancelled: {
    label: "Cancelled",
    bg: "#f3f4f6",
    fg: "#4b5563",
    border: "#d1d5db",
    Icon: Ban,
  },
  queued: {
    label: "Queued",
    bg: "#f8fafc",
    fg: "#334155",
    border: "#cbd5e1",
    Icon: Clock,
  },
};

export function StatusBadge({ status }: { status: AnyStatus }) {
  const key = status.toLowerCase();
  const cfg = STATUS_MAP[key] || {
    label: status.replace(/_/g, " "),
    bg: "#eef2ff",
    fg: "#3730a3",
    border: "#c7d2fe",
    Icon: Loader2,
  };
  const Icon = cfg.Icon;
  const spinning = !STATUS_MAP[key];

  return (
    <span
      className="status-badge"
      style={{
        backgroundColor: cfg.bg,
        color: cfg.fg,
        borderColor: cfg.border,
      }}
    >
      <Icon size={14} className={spinning ? "spin" : ""} aria-hidden="true" />
      <span>{cfg.label}</span>
    </span>
  );
}
