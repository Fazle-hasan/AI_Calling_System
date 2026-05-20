"use client";

import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { formatDate, formatDuration, statusColor } from "@/lib/utils";

export default function CallsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["calls"],
    queryFn: () => endpoints.calls.list({ limit: 100 }),
    refetchInterval: 6_000,
  });
  const calls = data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <div className="text-sm text-white/50">Calls</div>
        <h1 className="text-3xl font-semibold tracking-tight">All calls</h1>
      </div>

      <div className="card overflow-hidden p-0">
        <table className="w-full">
          <thead className="bg-white/5 text-left text-xs uppercase tracking-wide text-white/50">
            <tr>
              <th className="table-cell">When</th>
              <th className="table-cell">Candidate</th>
              <th className="table-cell">Dir.</th>
              <th className="table-cell">Voice</th>
              <th className="table-cell">Duration</th>
              <th className="table-cell">Status</th>
              <th className="table-cell text-right">Open</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {isLoading && (
              <tr>
                <td colSpan={7} className="table-cell text-center text-white/50">
                  Loading…
                </td>
              </tr>
            )}
            {calls.map((c) => (
              <tr key={c.id} className="hover:bg-white/[0.03]">
                <td className="table-cell whitespace-nowrap">{formatDate(c.created_at)}</td>
                <td className="table-cell">
                  {c.candidates?.name ?? <span className="text-white/50">unknown</span>}
                  <div className="text-xs font-mono text-white/50">
                    {c.candidates?.phone ?? c.from_number}
                  </div>
                </td>
                <td className="table-cell capitalize">{c.direction}</td>
                <td className="table-cell">{c.voice_provider}</td>
                <td className="table-cell">{formatDuration(c.duration_seconds)}</td>
                <td className="table-cell">
                  <Badge className={statusColor[c.status] ?? ""}>{c.status}</Badge>
                </td>
                <td className="table-cell text-right">
                  <Link href={`/calls/${c.id}`} className="text-indigo-300 hover:underline">
                    Open →
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
