"use client";

import { useEffect, useRef, useState } from "react";
import { endpoints } from "@/lib/api";
import { VoiceToggle } from "@/components/VoiceToggle";
import { cn } from "@/lib/utils";
import {
  PhoneCall,
  CheckCircle2,
  AlertTriangle,
  Loader2,
  MessageSquare,
  Send,
  RotateCcw,
} from "lucide-react";
import { toast } from "sonner";

type Voice = "smallest" | "deepgram";
type Mode = "phone" | "chat";

type CallResult =
  | { kind: "ok"; call_id: string; candidate_id: string }
  | { kind: "err"; message: string }
  | null;

type ChatTurn = { role: "user" | "model"; text: string };

export default function TalkPage() {
  const [mode, setMode] = useState<Mode>("phone");

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header>
        <div className="text-sm text-white/50">Calls</div>
        <h1 className="text-3xl font-semibold tracking-tight">Talk to a candidate</h1>
        <p className="mt-1 text-sm text-white/60">
          Place a real phone call, or chat with the recruiter agent right here in the browser
          (no telephony needed — good for testing the flow).
        </p>
      </header>

      <div className="inline-flex rounded-xl border border-white/10 bg-white/5 p-1 text-sm">
        {(
          [
            { v: "phone", label: "Phone Call", icon: PhoneCall },
            { v: "chat", label: "Browser Chat", icon: MessageSquare },
          ] as const
        ).map((o) => {
          const Icon = o.icon;
          const active = mode === o.v;
          return (
            <button
              key={o.v}
              type="button"
              onClick={() => setMode(o.v)}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg px-3.5 py-1.5 transition",
                active
                  ? "bg-indigo-500 text-white shadow"
                  : "text-white/60 hover:text-white"
              )}
            >
              <Icon size={14} />
              {o.label}
            </button>
          );
        })}
      </div>

      {mode === "phone" ? <PhoneCallPanel /> : <ChatPanel />}
    </div>
  );
}

// ─── Phone call panel ────────────────────────────────────────────────────

function PhoneCallPanel() {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [voice, setVoice] = useState<Voice>("smallest");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<CallResult>(null);

  const canSubmit = name.trim().length > 0 && phone.trim().length >= 4 && !busy;

  async function placeCall(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setResult(null);
    try {
      const res = await endpoints.calls.quick(name.trim(), phone.trim(), voice);
      setResult({ kind: "ok", call_id: res.call_id, candidate_id: res.candidate_id });
      toast.success("Call placed");
    } catch (e: any) {
      const msg = e?.response?.data?.detail || e?.message || "Call failed";
      setResult({ kind: "err", message: String(msg) });
      toast.error(String(msg));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <form onSubmit={placeCall} className="card space-y-5">
        <Field label="Name">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Rohit Sharma"
            className={inputClass}
            autoComplete="off"
            disabled={busy}
          />
        </Field>
        <Field label="Phone number" hint="E.164 preferred. Bare 10-digit Indian numbers will be auto-prefixed with +91.">
          <input
            type="tel"
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+91 98765 43210"
            className={inputClass}
            autoComplete="off"
            disabled={busy}
          />
        </Field>
        <Field label="Voice">
          <VoiceToggle value={voice} onChange={setVoice} />
        </Field>
        <div className="flex items-center gap-3 pt-1">
          <button type="submit" disabled={!canSubmit} className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 px-5 py-2.5 text-sm font-medium text-white shadow-lg transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? <Loader2 size={16} className="animate-spin" /> : <PhoneCall size={16} />}
            {busy ? "Placing call…" : "Call"}
          </button>
          <button
            type="button"
            onClick={() => {
              setName("");
              setPhone("");
              setResult(null);
            }}
            disabled={busy}
            className="text-sm text-white/50 transition hover:text-white/80 disabled:opacity-40"
          >
            Clear
          </button>
        </div>
      </form>

      {result?.kind === "ok" && (
        <div className="card mt-6">
          <div className="flex items-center gap-2 text-emerald-300">
            <CheckCircle2 size={18} />
            <div className="font-medium">Call initiated</div>
          </div>
          <div className="mt-2 text-xs text-white/60">
            Call ID: <code className="rounded bg-white/10 px-1.5 py-0.5">{result.call_id}</code>
          </div>
          <div className="mt-4 flex gap-3">
            <a href={`/calls/${result.call_id}`} className="btn-primary">View call →</a>
            <a href={`/candidates/${result.candidate_id}`} className="text-sm text-white/60 transition hover:text-white">
              View candidate →
            </a>
          </div>
        </div>
      )}

      {result?.kind === "err" && (
        <div className="card mt-6 border-amber-400/30 bg-amber-500/5">
          <div className="flex items-start gap-2 text-amber-200">
            <AlertTriangle size={18} className="mt-0.5" />
            <div>
              <div className="font-medium">Could not place call</div>
              <div className="mt-1 text-xs text-white/70">{result.message}</div>
              <div className="mt-2 text-xs text-white/40">
                If this says &quot;telephony provider error&quot;, Vapi credentials
                (<code>VAPI_API_KEY</code>, <code>VAPI_ASSISTANT_ID</code>, <code>VAPI_PHONE_NUMBER_ID</code>)
                are not configured in <code>.env</code> yet. Use <span className="text-white/70">Browser Chat</span> above
                to test the agent without a phone.
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

// ─── Browser chat panel ──────────────────────────────────────────────────

function ChatPanel() {
  const [name, setName] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [history.length, busy]);

  async function startConversation() {
    setBusy(true);
    try {
      const res = await endpoints.chat.start(name.trim() || undefined);
      setConversationId(res.conversation_id);
      setHistory([{ role: "model", text: res.opening }]);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Could not start chat");
    } finally {
      setBusy(false);
    }
  }

  async function sendMessage(e?: React.FormEvent) {
    e?.preventDefault();
    if (!conversationId || !draft.trim() || busy) return;
    const text = draft.trim();
    setDraft("");
    setHistory((h) => [...h, { role: "user", text }]);
    setBusy(true);
    try {
      const res = await endpoints.chat.message(conversationId, text);
      setHistory(res.history);
    } catch (e: any) {
      const msg = e?.response?.data?.detail || "Reply failed";
      toast.error(msg);
      // Roll back the optimistic user message.
      setHistory((h) => h.slice(0, -1));
      setDraft(text);
    } finally {
      setBusy(false);
    }
  }

  async function reset() {
    if (conversationId) {
      try { await endpoints.chat.end(conversationId); } catch { /* noop */ }
    }
    setConversationId(null);
    setHistory([]);
    setDraft("");
  }

  if (!conversationId) {
    return (
      <div className="card space-y-5">
        <Field label="Candidate name" hint="Optional — used in the agent's opening line.">
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Rohit Sharma"
            className={inputClass}
            disabled={busy}
            onKeyDown={(e) => { if (e.key === "Enter") startConversation(); }}
          />
        </Field>
        <div>
          <button onClick={startConversation} disabled={busy} className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 px-5 py-2.5 text-sm font-medium text-white shadow-lg transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-50">
            {busy ? <Loader2 size={16} className="animate-spin" /> : <MessageSquare size={16} />}
            {busy ? "Starting…" : "Start chat"}
          </button>
        </div>
        <div className="text-xs text-white/40">
          You&apos;ll play the candidate; the agent will play the recruiter from your <code>.env</code>{" "}
          (company, role, salary, recruiter name).
        </div>
      </div>
    );
  }

  return (
    <div className="card flex flex-col gap-4 p-0">
      <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <div className="text-xs text-white/50">
          Recruiter chat {name && <span className="text-white/70">· candidate: {name}</span>}
        </div>
        <button onClick={reset} className="inline-flex items-center gap-1.5 text-xs text-white/50 transition hover:text-white">
          <RotateCcw size={12} /> Reset
        </button>
      </div>

      <div ref={scrollRef} className="flex max-h-[55vh] flex-col gap-3 overflow-y-auto px-4 py-3">
        {history.map((m, i) => (
          <div
            key={i}
            className={cn(
              "max-w-[85%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed",
              m.role === "model"
                ? "self-start bg-white/10 text-white/90"
                : "self-end bg-indigo-500 text-white"
            )}
          >
            {m.text}
          </div>
        ))}
        {busy && (
          <div className="self-start inline-flex items-center gap-2 rounded-2xl bg-white/5 px-3.5 py-2 text-xs text-white/50">
            <Loader2 size={12} className="animate-spin" /> Recruiter is typing…
          </div>
        )}
      </div>

      <form onSubmit={sendMessage} className="flex items-end gap-2 border-t border-white/10 p-3">
        <textarea
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Type as the candidate…"
          rows={1}
          className="flex-1 resize-none rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-sm text-white placeholder-white/30 outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20"
          disabled={busy}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              sendMessage();
            }
          }}
        />
        <button
          type="submit"
          disabled={busy || !draft.trim()}
          className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white shadow disabled:opacity-40"
          aria-label="Send"
        >
          <Send size={14} />
        </button>
      </form>
    </div>
  );
}

// ─── Shared bits ─────────────────────────────────────────────────────────

const inputClass =
  "w-full rounded-xl border border-white/10 bg-black/30 px-3.5 py-2.5 text-sm text-white placeholder-white/30 outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div>
      <label className="mb-1.5 block text-xs font-medium uppercase tracking-wide text-white/50">
        {label}
      </label>
      {children}
      {hint && <div className="mt-1.5 text-xs text-white/40">{hint}</div>}
    </div>
  );
}
