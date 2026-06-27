"use client";

import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { endpoints, type Candidate } from "@/lib/api";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { VoiceToggle } from "@/components/VoiceToggle";
import { formatDate, statusColor } from "@/lib/utils";
import { PhoneCall, Search, Users } from "lucide-react";
import { toast } from "sonner";

export default function CandidatesPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string | "">("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [voice, setVoice] = useState<"smallest" | "deepgram">("smallest");

  const { data, isLoading } = useQuery({
    queryKey: ["candidates", search, statusFilter],
    queryFn: () =>
      endpoints.candidates.list({
        search: search || undefined,
        status: statusFilter || undefined,
        limit: 200,
      }),
    refetchInterval: 10_000,
  });

  const callOne = useMutation({
    mutationFn: (id: string) => endpoints.calls.trigger(id, voice),
    onSuccess: () => {
      toast.success("Call initiated");
      qc.invalidateQueries({ queryKey: ["candidates"] });
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Failed to place call"),
  });

  const callBatch = useMutation({
    mutationFn: (ids: string[]) => endpoints.calls.batch(ids, voice),
    onSuccess: (r) => {
      const ok = r.results.filter((x: any) => !x.error).length;
      const err = r.results.length - ok;
      toast.success(`Started ${ok} calls${err ? ` (${err} failed)` : ""}`);
      setSelected(new Set());
      qc.invalidateQueries({ queryKey: ["candidates"] });
    },
  });

  const items = data ?? [];
  const allSelected = items.length > 0 && selected.size === items.length;

  const toggleAll = () => {
    if (allSelected) setSelected(new Set());
    else setSelected(new Set(items.map((c) => c.id)));
  };

  const selectionArr = useMemo(() => Array.from(selected), [selected]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-sm text-white/50 flex items-center gap-1.5">
            <Users size={14} /> Candidates
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">All candidates</h1>
        </div>
        <div className="flex items-center gap-3">
          <VoiceToggle value={voice} onChange={setVoice} />
          <button
            disabled={!selected.size || callBatch.isPending}
            onClick={() => callBatch.mutate(selectionArr)}
            className="btn-primary"
          >
            <PhoneCall size={14} />
            Call {selected.size || ""} selected
          </button>
        </div>
      </div>

      <div className="card flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[240px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-white/40" />
          <input
            className="input pl-9"
            placeholder="Search name, phone, email…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="input w-auto"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          <option value="new">New</option>
          <option value="queued">Queued</option>
          <option value="calling">Calling</option>
          <option value="called">Called</option>
          <option value="do_not_call">Do not call</option>
          <option value="invalid">Invalid</option>
          <option value="error">Error</option>
          <option value="no_answer">Unanswered</option>
        </select>
      </div>

      <div className="card overflow-hidden p-0">
        <table className="w-full">
          <thead className="bg-white/5 text-left text-xs uppercase tracking-wide text-white/50">
            <tr>
              <th className="table-cell w-10">
                <input
                  type="checkbox"
                  checked={allSelected}
                  onChange={toggleAll}
                  className="accent-indigo-500"
                />
              </th>
              <th className="table-cell">Name</th>
              <th className="table-cell">Phone</th>
              <th className="table-cell">Experience</th>
              <th className="table-cell">Status</th>
              <th className="table-cell">Last called</th>
              <th className="table-cell text-right">Action</th>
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
            {!isLoading && items.length === 0 && (
              <tr>
                <td colSpan={7} className="table-cell text-center text-white/50">
                  No candidates yet —{" "}
                  <Link href="/upload" className="text-indigo-300 underline">
                    upload a CSV
                  </Link>
                  .
                </td>
              </tr>
            )}
            {items.map((c: Candidate) => (
              <tr key={c.id} className="hover:bg-white/[0.03]">
                <td className="table-cell">
                  <input
                    type="checkbox"
                    checked={selected.has(c.id)}
                    onChange={(e) => {
                      const n = new Set(selected);
                      e.target.checked ? n.add(c.id) : n.delete(c.id);
                      setSelected(n);
                    }}
                    className="accent-indigo-500"
                  />
                </td>
                <td className="table-cell">
                  <Link href={`/candidates/${c.id}`} className="font-medium hover:underline">
                    {c.name}
                  </Link>
                  {c.current_role && (
                    <div className="text-xs text-white/50">{c.current_role}</div>
                  )}
                </td>
                <td className="table-cell font-mono text-sm">{c.phone}</td>
                <td className="table-cell text-white/70">
                  {c.experience_years == null ? "—" : `${c.experience_years} yr`}
                </td>
                <td className="table-cell">
                  <Badge className={statusColor[c.status] ?? ""}>{c.status}</Badge>
                </td>
                <td className="table-cell text-white/60">{formatDate(c.last_called_at)}</td>
                <td className="table-cell text-right">
                  <button
                    className="btn-ghost"
                    disabled={callOne.isPending || c.status === "do_not_call"}
                    onClick={() => callOne.mutate(c.id)}
                  >
                    <PhoneCall size={14} /> Call
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
