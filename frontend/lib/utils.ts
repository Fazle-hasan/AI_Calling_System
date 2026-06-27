import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDate(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(seconds?: number | null) {
  if (!seconds) return "—";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return `${m}m ${s}s`;
}

export const interestColor: Record<string, string> = {
  high: "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30",
  medium: "bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30",
  low: "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30",
  not_interested: "bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30",
  unclear: "bg-white/10 text-white/70 ring-1 ring-white/15",
};

export const statusColor: Record<string, string> = {
  new: "bg-sky-500/15 text-sky-300 ring-1 ring-sky-500/30",
  queued: "bg-indigo-500/15 text-indigo-300 ring-1 ring-indigo-500/30",
  calling: "bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30 animate-pulse",
  called: "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30",
  do_not_call: "bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30",
  invalid: "bg-white/10 text-white/70 ring-1 ring-white/15",
  error: "bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30",
  completed: "bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-500/30",
  in_progress: "bg-amber-500/15 text-amber-300 ring-1 ring-amber-500/30",
  failed: "bg-rose-500/15 text-rose-300 ring-1 ring-rose-500/30",
  no_answer: "bg-white/10 text-white/70 ring-1 ring-white/15",
  busy: "bg-white/10 text-white/70 ring-1 ring-white/15",
};
