"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { endpoints } from "@/lib/api";
import { Pause, Play, ScrollText, Search } from "lucide-react";

type Tab = "app" | "error" | "calls";

export default function LogsPage() {
  const [tab, setTab] = useState<Tab>("app");
  const [grep, setGrep] = useState("");
  const [lines, setLines] = useState(300);
  const [autoRefresh, setAutoRefresh] = useState(true);

  const filesQ = useQuery({
    queryKey: ["log-files"],
    queryFn: endpoints.logs.list,
  });

  const tailQ = useQuery({
    queryKey: ["log-tail", tab, lines, grep],
    queryFn: () => endpoints.logs.tail(tab, lines, grep || undefined),
    refetchInterval: autoRefresh ? 2000 : false,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm text-white/50 flex items-center gap-1.5">
            <ScrollText size={14} /> Debug
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">Logs</h1>
          <p className="mt-1 text-sm text-white/60">
            Live tail from the backend. Files rotate daily; errors kept 90 days.
          </p>
        </div>
        <button
          onClick={() => setAutoRefresh((v) => !v)}
          className="btn-ghost"
        >
          {autoRefresh ? <Pause size={14} /> : <Play size={14} />}
          {autoRefresh ? "Pause" : "Resume"}
        </button>
      </div>

      <div className="card flex flex-wrap items-center gap-3">
        <div className="inline-flex rounded-xl border border-white/10 bg-white/5 p-1">
          {(["app", "error", "calls"] as const).map((t) => {
            const f = filesQ.data?.files.find((x) => x.name === t);
            return (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={
                  "rounded-lg px-3 py-1.5 text-sm transition " +
                  (tab === t ? "bg-indigo-500 text-white" : "text-white/70 hover:text-white")
                }
              >
                <span className="font-medium capitalize">{t}</span>
                {f && (
                  <span className="ml-2 text-xs text-white/50">
                    {(f.size_bytes / 1024).toFixed(1)} KB
                  </span>
                )}
              </button>
            );
          })}
        </div>

        <div className="relative flex-1 min-w-[240px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
          <input
            className="input pl-9"
            placeholder="Filter (case-insensitive)…"
            value={grep}
            onChange={(e) => setGrep(e.target.value)}
          />
        </div>

        <select
          className="input w-auto"
          value={lines}
          onChange={(e) => setLines(Number(e.target.value))}
        >
          <option value={100}>last 100</option>
          <option value={300}>last 300</option>
          <option value={1000}>last 1k</option>
          <option value={3000}>last 3k</option>
        </select>
      </div>

      <div className="card p-0">
        <div className="border-b border-white/10 px-4 py-2 text-xs text-white/50">
          {tailQ.isFetching ? "loading…" : `showing ${tailQ.data?.count ?? 0} entries`}
        </div>
        <div className="max-h-[70vh] overflow-auto">
          {tab === "calls" ? (
            <CallsTable items={tailQ.data?.items ?? []} />
          ) : (
            <pre className="px-4 py-3 font-mono text-[11px] leading-5 text-white/90 whitespace-pre-wrap">
              {(tailQ.data?.lines ?? []).join("\n") || "— no entries —"}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
}

function CallsTable({ items }: { items: any[] }) {
  if (!items.length) {
    return <div className="px-4 py-6 text-center text-sm text-white/50">No call events yet.</div>;
  }
  return (
    <table className="w-full text-sm">
      <thead className="sticky top-0 bg-white/5 text-left text-xs uppercase tracking-wide text-white/50">
        <tr>
          <th className="table-cell">Time</th>
          <th className="table-cell">Event</th>
          <th className="table-cell">Call ID</th>
          <th className="table-cell">Details</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-white/5">
        {items.slice().reverse().map((it, i) => (
          <tr key={i} className="hover:bg-white/[0.03]">
            <td className="table-cell whitespace-nowrap text-white/60">
              {new Date(it.ts).toLocaleString("en-IN", {
                day: "2-digit",
                month: "short",
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
              })}
            </td>
            <td className="table-cell font-medium">{it.msg}</td>
            <td className="table-cell font-mono text-[11px] text-white/60">
              {it.call_id ? it.call_id.slice(0, 8) : "—"}
            </td>
            <td className="table-cell text-xs text-white/70">
              {Object.entries(it)
                .filter(([k]) => !["ts", "level", "logger", "msg", "call_id", "event_type"].includes(k))
                .map(([k, v]) => (
                  <span key={k} className="mr-3 inline-block">
                    <span className="text-white/40">{k}:</span>{" "}
                    <span className="font-mono">{String(v)}</span>
                  </span>
                ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
