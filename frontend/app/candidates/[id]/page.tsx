"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { endpoints } from "@/lib/api";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { VoiceToggle } from "@/components/VoiceToggle";
import { formatDate, formatDuration, statusColor } from "@/lib/utils";
import { PhoneCall, ArrowLeft } from "lucide-react";
import { toast } from "sonner";
import { useState } from "react";

export default function CandidateDetail() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [voice, setVoice] = useState<"smallest" | "deepgram">("smallest");

  const { data, isLoading } = useQuery({
    queryKey: ["candidate", id],
    queryFn: () => endpoints.candidates.get(id),
    refetchInterval: 6_000,
    enabled: !!id,
  });

  const call = useMutation({
    mutationFn: () => endpoints.calls.trigger(id, voice),
    onSuccess: () => {
      toast.success("Call initiated");
      qc.invalidateQueries({ queryKey: ["candidate", id] });
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Failed to place call"),
  });

  if (isLoading || !data) return <div className="text-white/60">Loading…</div>;
  const { candidate, calls } = data;

  return (
    <div className="space-y-6">
      <Link href="/candidates" className="inline-flex items-center gap-2 text-sm text-white/60 hover:text-white">
        <ArrowLeft size={14} /> Back
      </Link>

      <div className="card flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-sm text-white/50">Candidate</div>
          <h1 className="text-3xl font-semibold tracking-tight">{candidate.name}</h1>
          <div className="mt-1 font-mono text-white/70">{candidate.phone}</div>
          {candidate.email && <div className="text-white/60">{candidate.email}</div>}
          <div className="mt-3 flex flex-wrap gap-2">
            <Badge className={statusColor[candidate.status] ?? ""}>{candidate.status}</Badge>
            {candidate.current_role && (
              <Badge className="bg-white/10 text-white/70">{candidate.current_role}</Badge>
            )}
            {candidate.experience_years != null && (
              <Badge className="bg-white/10 text-white/70">
                {candidate.experience_years} yr exp
              </Badge>
            )}
          </div>
          {candidate.notes && (
            <p className="mt-4 max-w-xl text-sm text-white/70">{candidate.notes}</p>
          )}
        </div>
        <div className="flex flex-col items-end gap-3">
          <VoiceToggle value={voice} onChange={setVoice} />
          <button
            disabled={call.isPending || candidate.status === "do_not_call"}
            onClick={() => call.mutate()}
            className="btn-primary"
          >
            <PhoneCall size={14} /> Call now
          </button>
          <div className="text-xs text-white/50">{candidate.call_attempts} past attempts</div>
        </div>
      </div>

      <section>
        <h2 className="mb-3 text-lg font-semibold">Call history</h2>
        <div className="card overflow-hidden p-0">
          <table className="w-full">
            <thead className="bg-white/5 text-left text-xs uppercase tracking-wide text-white/50">
              <tr>
                <th className="table-cell">When</th>
                <th className="table-cell">Direction</th>
                <th className="table-cell">Voice</th>
                <th className="table-cell">Duration</th>
                <th className="table-cell">Status</th>
                <th className="table-cell text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {calls.length === 0 && (
                <tr>
                  <td colSpan={6} className="table-cell text-center text-white/50">
                    No calls yet.
                  </td>
                </tr>
              )}
              {calls.map((c) => (
                <tr key={c.id} className="hover:bg-white/[0.03]">
                  <td className="table-cell">{formatDate(c.created_at)}</td>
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
      </section>
    </div>
  );
}
