"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { endpoints, baseURL } from "@/lib/api";
import { useParams } from "next/navigation";
import Link from "next/link";
import { Badge } from "@/components/Badge";
import { formatDate, formatDuration, interestColor, statusColor } from "@/lib/utils";
import { ArrowLeft, Bot, User, Sparkles, RefreshCw, Download } from "lucide-react";
import { toast } from "sonner";

export default function CallDetail() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();

  const { data, isLoading } = useQuery({
    queryKey: ["call", id],
    queryFn: () => endpoints.calls.get(id),
    refetchInterval: 4_000,
    enabled: !!id,
  });

  const requalify = useMutation({
    mutationFn: () => endpoints.calls.requalify(id),
    onSuccess: () => {
      toast.success("Re-qualified");
      qc.invalidateQueries({ queryKey: ["call", id] });
    },
    onError: (e: any) => toast.error(e?.response?.data?.detail || "Failed"),
  });

  if (isLoading || !data) return <div className="text-white/60">Loading…</div>;
  const { call, transcript, lead } = data;

  const handleDownloadTranscript = () => {
    if (!transcript || transcript.length === 0) return;
    const text = transcript
      .map((t: any) => `[${formatDate(t.timestamp)}] ${t.role.toUpperCase()}:\n${t.content}\n`)
      .join("\n");
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `transcript-${call.id}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <Link href="/calls" className="inline-flex items-center gap-2 text-sm text-white/60 hover:text-white">
        <ArrowLeft size={14} /> Back
      </Link>

      <div className="card flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-sm text-white/50">Call</div>
          <h1 className="text-3xl font-semibold tracking-tight">
            {call.candidates?.name ?? "Unknown caller"}
          </h1>
          <div className="mt-1 font-mono text-white/70">
            {call.candidates?.phone ?? call.from_number ?? call.to_number}
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            <Badge className={statusColor[call.status] ?? ""}>{call.status}</Badge>
            <Badge className="bg-white/10 text-white/70">{call.direction}</Badge>
            <Badge className="bg-white/10 text-white/70">voice: {call.voice_provider}</Badge>
            <Badge className="bg-white/10 text-white/70">
              {formatDuration(call.duration_seconds)}
            </Badge>
            <Badge className="bg-white/10 text-white/70">{formatDate(call.created_at)}</Badge>
          </div>
        </div>
        <button onClick={() => requalify.mutate()} className="btn-ghost">
          <RefreshCw size={14} /> Re-qualify
        </button>
      </div>

      {lead ? (
        <section className="card">
          <div className="mb-3 flex items-center gap-2 text-sm font-medium">
            <Sparkles size={16} className="text-amber-300" />
            Lead qualification
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge className={lead.is_lead ? "bg-emerald-500/20 text-emerald-300" : "bg-rose-500/20 text-rose-300"}>
              {lead.is_lead ? "Lead" : "Not a lead"}
            </Badge>
            <Badge className={interestColor[lead.interest_level] ?? ""}>
              {lead.interest_level.replace("_", " ")}
            </Badge>
            {lead.sentiment && (
              <Badge className="bg-white/10 text-white/70">sentiment: {lead.sentiment}</Badge>
            )}
            {lead.next_action && (
              <Badge className="bg-indigo-500/20 text-indigo-200">next: {lead.next_action}</Badge>
            )}
            {lead.confidence != null && (
              <Badge className="bg-white/10 text-white/60">
                confidence {Math.round((lead.confidence ?? 0) * 100)}%
              </Badge>
            )}
          </div>
          {lead.summary && <p className="mt-4 text-sm text-white/80">{lead.summary}</p>}
          <dl className="mt-4 grid gap-3 text-sm md:grid-cols-2">
            <Field label="Experience" value={lead.experience_years != null ? `${lead.experience_years} yr` : "—"} />
            <Field label="Current CTC" value={lead.current_ctc} />
            <Field label="Expected CTC" value={lead.expected_ctc} />
            <Field label="Notice period" value={lead.notice_period} />
            <Field label="Location" value={lead.current_location} />
            <Field label="Shift preference" value={lead.shift_preference} />
            <Field
              label="Willing to relocate"
              value={
                lead.willing_to_relocate == null ? "—" : lead.willing_to_relocate ? "Yes" : "No"
              }
            />
            <Field label="Languages" value={lead.languages_spoken?.join(", ")} />
          </dl>
          {lead.key_objections && lead.key_objections.length > 0 && (
            <div className="mt-4">
              <div className="label mb-1">Objections</div>
              <ul className="list-disc pl-5 text-sm text-white/70">
                {lead.key_objections.map((o, i) => (
                  <li key={i}>{o}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      ) : (
        <div className="card text-sm text-white/60">
          No qualification yet. It will appear a few seconds after the call ends.
        </div>
      )}

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold">Transcript</h2>
          <button
            onClick={handleDownloadTranscript}
            disabled={transcript.length === 0}
            className="btn-ghost flex items-center gap-2 disabled:opacity-50"
            title="Download Transcript"
          >
            <Download size={14} /> Download
          </button>
        </div>
        <div className="card space-y-3">
          {transcript.length === 0 && (
            <div className="text-sm text-white/50">No transcript yet.</div>
          )}
          {transcript.map((t) => {
            const isAgent = t.role === "agent";
            return (
              <div
                key={t.id}
                className={`flex gap-3 ${isAgent ? "flex-row" : "flex-row-reverse"}`}
              >
                <div
                  className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                    isAgent ? "bg-indigo-500/20 text-indigo-200" : "bg-emerald-500/20 text-emerald-200"
                  }`}
                >
                  {isAgent ? <Bot size={14} /> : <User size={14} />}
                </div>
                <div
                  className={`max-w-[75%] rounded-2xl px-4 py-2 text-sm ${
                    isAgent
                      ? "bg-white/5 text-white/90"
                      : "bg-emerald-500/10 text-emerald-50 ring-1 ring-emerald-500/20"
                  }`}
                >
                  <div className="mb-1 text-[10px] uppercase tracking-wide text-white/40">
                    {isAgent ? "Agent" : "Candidate"} · {formatDate(t.timestamp)}
                  </div>
                  <div className="whitespace-pre-wrap">{t.content}</div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {call.recording_url && (
        <section className="card">
          <div className="mb-2 flex items-center justify-between">
            <div className="label">Recording</div>
            <a
              href={`${baseURL}/calls/${call.id}/recording?download=1`}
              download={`recording-${call.id}.mp3`}
              target="_blank"
              rel="noreferrer"
              className="btn-ghost flex items-center gap-2 text-xs"
            >
              <Download size={12} /> Download Audio
            </a>
          </div>
          <audio controls src={`${baseURL}/calls/${call.id}/recording`} className="w-full" />
        </section>
      )}
    </div>
  );
}

function Field({ label, value }: { label: string; value?: string | null }) {
  return (
    <div>
      <div className="label">{label}</div>
      <div className="text-white/90">{value || "—"}</div>
    </div>
  );
}
