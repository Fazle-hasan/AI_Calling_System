import { cn } from "@/lib/utils";

export function KPI({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string | number;
  hint?: string;
  accent?: "indigo" | "cyan" | "emerald" | "amber" | "rose";
}) {
  const ring = {
    indigo: "ring-indigo-400/30",
    cyan: "ring-cyan-400/30",
    emerald: "ring-emerald-400/30",
    amber: "ring-amber-400/30",
    rose: "ring-rose-400/30",
  }[accent ?? "indigo"];

  return (
    <div className={cn("kpi relative overflow-hidden", `ring-1 ${ring}`)}>
      <div className="label">{label}</div>
      <div className="mt-1 text-3xl font-semibold tracking-tight">{value}</div>
      {hint && <div className="mt-1 text-xs text-white/50">{hint}</div>}
    </div>
  );
}
