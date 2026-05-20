"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api";
import { useState } from "react";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { formatDate, interestColor } from "@/lib/utils";
import { Filter, Sparkles } from "lucide-react";

export default function LeadsPage() {
  const [level, setLevel] = useState<string>("");

  const { data, isLoading } = useQuery({
    queryKey: ["leads", level],
    queryFn: () => endpoints.leads.list({ interest_level: level || undefined, limit: 200 }),
    refetchInterval: 10_000,
  });

  const items = data ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm text-white/50 flex items-center gap-1.5">
            <Sparkles size={14} /> Leads
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">Qualified candidates</h1>
        </div>
        <div className="flex items-center gap-2">
          <Filter size={14} className="text-white/50" />
          <select
            className="input w-auto"
            value={level}
            onChange={(e) => setLevel(e.target.value)}
          >
            <option value="">All interest levels</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="not_interested">Not interested</option>
            <option value="unclear">Unclear</option>
          </select>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {isLoading && <div className="text-white/60">Loading…</div>}
        {!isLoading && items.length === 0 && (
          <div className="card col-span-full text-sm text-white/60">
            No leads yet. Start calling candidates from the{" "}
            <Link href="/candidates" className="text-indigo-300 underline">
              candidates
            </Link>{" "}
            page.
          </div>
        )}
        {items.map((l) => (
          <Link
            key={l.id}
            href={`/calls/${l.call_id}`}
            className="card block transition hover:ring-1 hover:ring-indigo-400/30"
          >
            <div className="flex items-start justify-between">
              <div>
                <div className="text-base font-semibold">{l.candidates?.name ?? "Unknown"}</div>
                <div className="font-mono text-xs text-white/60">{l.candidates?.phone}</div>
              </div>
              <Badge className={interestColor[l.interest_level] ?? ""}>
                {l.interest_level.replace("_", " ")}
              </Badge>
            </div>
            <p className="mt-3 line-clamp-3 text-sm text-white/70">{l.summary}</p>
            <div className="mt-3 flex flex-wrap gap-1.5 text-xs">
              {l.expected_ctc && (
                <Badge className="bg-white/10 text-white/70">CTC: {l.expected_ctc}</Badge>
              )}
              {l.notice_period && (
                <Badge className="bg-white/10 text-white/70">NP: {l.notice_period}</Badge>
              )}
              {l.next_action && (
                <Badge className="bg-indigo-500/20 text-indigo-200">
                  {l.next_action}
                </Badge>
              )}
              {l.calls?.voice_provider && (
                <Badge className="bg-white/10 text-white/50">
                  {l.calls.voice_provider}
                </Badge>
              )}
            </div>
            <div className="mt-3 text-xs text-white/50">{formatDate(l.created_at)}</div>
          </Link>
        ))}
      </div>
    </div>
  );
}
