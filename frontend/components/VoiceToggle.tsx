"use client";

import { cn } from "@/lib/utils";

type Voice = "smallest" | "deepgram";

export function VoiceToggle({
  value,
  onChange,
  compact = false,
}: {
  value: Voice;
  onChange: (v: Voice) => void;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "inline-flex rounded-xl border border-white/10 bg-white/5 p-1",
        compact ? "text-xs" : "text-sm"
      )}
    >
      {(["smallest", "deepgram"] as const).map((v) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          className={cn(
            "rounded-lg px-3 py-1.5 transition",
            value === v
              ? "bg-indigo-500 text-white shadow"
              : "text-white/60 hover:text-white"
          )}
        >
          {v === "smallest" ? "Smallest.ai" : "Deepgram Aura"}
        </button>
      ))}
    </div>
  );
}
