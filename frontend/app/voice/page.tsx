"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { endpoints } from "@/lib/api";
import { cn } from "@/lib/utils";
import {
  Mic,
  MicOff,
  Phone,
  PhoneOff,
  Loader2,
  Settings,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  Volume2,
  StopCircle,
} from "lucide-react";
import { toast } from "sonner";

type Provider = "smallest" | "deepgram";
type ChatTurn = { role: "user" | "model"; text: string };
type CallState =
  | "idle"
  | "connecting"
  | "agent_speaking"
  | "awaiting_user"
  | "recording"
  | "transcribing"
  | "thinking";

const COMPANY = "Acme BPO";
const RECRUITER = "Priya";

export default function VoiceCallPage() {
  // ── Voice settings ─────────────────────────────────────────────
  const { data: providers, error: providersError } = useQuery({
    queryKey: ["/tts/voices"],
    queryFn: () => endpoints.tts.voices(),
    staleTime: 60_000,
  });

  const [provider, setProvider] = useState<Provider>("smallest");
  const [voiceId, setVoiceId] = useState<string>("");
  const [speed, setSpeed] = useState<number>(1.0);
  const [language, setLanguage] = useState<string>("en");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [showTranscript, setShowTranscript] = useState(true);

  const current = useMemo(
    () => providers?.find((p) => p.id === provider),
    [providers, provider]
  );

  useEffect(() => {
    if (!current) return;
    setVoiceId(current.default_voice || current.voices[0]?.id || "");
    if (!current.languages.includes(language)) {
      setLanguage(current.languages[0] || "en");
    }
  }, [current?.id]);

  // ── Call state ─────────────────────────────────────────────────
  const [callState, setCallState] = useState<CallState>("idle");
  const [name, setName] = useState("");
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [history, setHistory] = useState<ChatTurn[]>([]);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Refs for audio + mic + timers
  const audioRef = useRef<HTMLAudioElement>(null);
  const objectUrlRef = useRef<string | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const callStartRef = useRef<number | null>(null);
  const tickRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);

  // Tick the call duration once a call is connected.
  useEffect(() => {
    if (callState === "idle") {
      if (tickRef.current) clearInterval(tickRef.current);
      tickRef.current = null;
      setElapsedSeconds(0);
      callStartRef.current = null;
      return;
    }
    if (callState !== "idle" && callStartRef.current === null) {
      callStartRef.current = Date.now();
    }
    if (!tickRef.current) {
      tickRef.current = setInterval(() => {
        if (callStartRef.current) {
          setElapsedSeconds(Math.floor((Date.now() - callStartRef.current) / 1000));
        }
      }, 500);
    }
  }, [callState]);

  // Auto-scroll transcript.
  useEffect(() => {
    if (transcriptRef.current) {
      transcriptRef.current.scrollTop = transcriptRef.current.scrollHeight;
    }
  }, [history.length]);

  // Cleanup on unmount.
  useEffect(() => {
    return () => {
      stopPlayback();
      cleanupMic();
      if (tickRef.current) clearInterval(tickRef.current);
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // ── Audio playback helpers ────────────────────────────────────
  function stopPlayback() {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current.onended = null;
    }
  }

  async function speak(text: string): Promise<void> {
    if (!text.trim() || !voiceId) return;
    return new Promise(async (resolve) => {
      try {
        const blob = await endpoints.tts.previewBlob({
          provider,
          voice_id: voiceId,
          text,
          speed,
          language,
          sample_rate: 24000,
        });
        const url = URL.createObjectURL(blob);
        if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = url;
        if (!audioRef.current) return resolve();
        audioRef.current.src = url;
        audioRef.current.onended = () => resolve();
        await audioRef.current.play().catch(() => resolve());
      } catch (e: any) {
        const detail = await extractBlobError(e);
        toast.error(`TTS: ${detail}`);
        resolve();
      }
    });
  }

  function interruptAndListen() {
    stopPlayback();
    setCallState("awaiting_user");
  }

  // ── Mic recording ─────────────────────────────────────────────
  async function ensureMic(): Promise<MediaStream | null> {
    if (streamRef.current) return streamRef.current;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      streamRef.current = stream;
      return stream;
    } catch (e: any) {
      toast.error("Microphone permission denied or unavailable");
      return null;
    }
  }

  function cleanupMic() {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try { recorderRef.current.stop(); } catch { /* noop */ }
    }
    recorderRef.current = null;
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    chunksRef.current = [];
  }

  function pickRecorderMime(): { mimeType?: string; ext: string } {
    const candidates = [
      { mime: "audio/webm;codecs=opus", ext: "webm" },
      { mime: "audio/webm", ext: "webm" },
      { mime: "audio/ogg;codecs=opus", ext: "ogg" },
      { mime: "audio/mp4", ext: "m4a" },
    ];
    for (const c of candidates) {
      if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(c.mime)) {
        return { mimeType: c.mime, ext: c.ext };
      }
    }
    return { ext: "webm" };
  }

  async function startRecording() {
    if (callState === "recording") return;
    const stream = await ensureMic();
    if (!stream) return;
    stopPlayback();

    const { mimeType, ext } = pickRecorderMime();
    let recorder: MediaRecorder;
    try {
      recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
    } catch {
      recorder = new MediaRecorder(stream);
    }
    recorderRef.current = recorder;
    chunksRef.current = [];

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
    };
    recorder.onstop = async () => {
      const type = recorder.mimeType || mimeType || "audio/webm";
      const blob = new Blob(chunksRef.current, { type });
      chunksRef.current = [];
      if (blob.size < 1000) {
        toast.error("Too quiet — try again");
        setCallState("awaiting_user");
        return;
      }
      await handleUserAudio(blob, ext);
    };

    recorder.start();
    setCallState("recording");
  }

  function stopRecording() {
    const r = recorderRef.current;
    if (!r || r.state === "inactive") return;
    try { r.stop(); } catch { /* noop */ }
    setCallState("transcribing");
  }

  async function handleUserAudio(blob: Blob, ext: string) {
    if (!conversationId) {
      setCallState("awaiting_user");
      return;
    }
    setCallState("transcribing");
    let userText = "";
    try {
      const res = await endpoints.chat.transcribe(blob, `speech.${ext}`);
      userText = res.text.trim();
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Could not transcribe — try again");
      setCallState("awaiting_user");
      return;
    }
    if (!userText) {
      toast.error("No speech detected");
      setCallState("awaiting_user");
      return;
    }

    const optimistic: ChatTurn[] = [...history, { role: "user", text: userText }];
    setHistory(optimistic);

    setCallState("thinking");
    let reply = "";
    try {
      const res = await endpoints.chat.message(conversationId, userText);
      setHistory(res.history);
      const last = res.history[res.history.length - 1];
      if (last?.role === "model") reply = last.text;
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Agent reply failed");
      setHistory((h) => h.slice(0, -1));
      setCallState("awaiting_user");
      return;
    }

    if (reply) {
      setCallState("agent_speaking");
      await speak(reply);
    }
    setCallState("awaiting_user");
  }

  // ── Call control ──────────────────────────────────────────────
  async function startCall() {
    if (callState !== "idle" || !voiceId) return;
    setCallState("connecting");
    setHistory([]);
    try {
      const res = await endpoints.chat.start(name.trim() || undefined);
      setConversationId(res.conversation_id);
      setHistory([{ role: "model", text: res.opening }]);
      // Pre-request mic so the browser permission prompt happens up-front.
      await ensureMic();
      setCallState("agent_speaking");
      await speak(res.opening);
      setCallState("awaiting_user");
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Could not start call");
      setCallState("idle");
    }
  }

  async function endCall() {
    stopPlayback();
    cleanupMic();
    if (conversationId) {
      try { await endpoints.chat.end(conversationId); } catch { /* noop */ }
    }
    setConversationId(null);
    setCallState("idle");
  }

  // ── Render ────────────────────────────────────────────────────
  const onCall = callState !== "idle";
  const canTalk = callState === "awaiting_user" || callState === "recording";
  const statusLabel = useMemo(() => {
    switch (callState) {
      case "idle": return "Not connected";
      case "connecting": return "Connecting…";
      case "agent_speaking": return "Recruiter is speaking…";
      case "awaiting_user": return "Your turn — tap the mic to talk";
      case "recording": return "Listening… tap to stop";
      case "transcribing": return "Sending your reply…";
      case "thinking": return "Recruiter is thinking…";
    }
  }, [callState]);

  return (
    <div className="mx-auto max-w-2xl space-y-4">
      <header className="flex items-end justify-between">
        <div>
          <div className="text-sm text-white/50">Voice</div>
          <h1 className="text-3xl font-semibold tracking-tight">Voice Call (Test)</h1>
        </div>
        <button
          type="button"
          onClick={() => setSettingsOpen((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-1.5 text-xs text-white/70 transition hover:bg-white/10"
        >
          <Settings size={14} />
          Voice settings
          {settingsOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
        </button>
      </header>

      {/* Settings panel (collapsible) */}
      {settingsOpen && providers && current && (
        <div className="card space-y-4">
          <Field label="Provider">
            <div className="inline-flex rounded-xl border border-white/10 bg-white/5 p-1 text-sm">
              {providers.map((p) => {
                const active = provider === p.id;
                return (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => setProvider(p.id)}
                    disabled={!p.configured}
                    title={p.configured ? "" : `${p.label} API key not set in .env`}
                    className={cn(
                      "rounded-lg px-3 py-1.5 transition",
                      active ? "bg-indigo-500 text-white shadow" : "text-white/60 hover:text-white",
                      !p.configured && "cursor-not-allowed opacity-40"
                    )}
                  >
                    {p.label}
                    {!p.configured && <span className="ml-1 text-[10px]">(no key)</span>}
                  </button>
                );
              })}
            </div>
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Voice">
              <select value={voiceId} onChange={(e) => setVoiceId(e.target.value)} className={selectClass}>
                {current.voices.map((v) => (
                  <option key={v.id} value={v.id}>{v.label}</option>
                ))}
              </select>
            </Field>
            <Field label="Language">
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className={selectClass}
                disabled={current.languages.length <= 1}
              >
                {current.languages.map((l) => (
                  <option key={l} value={l}>{l.toUpperCase()}</option>
                ))}
              </select>
            </Field>
          </div>

          {current.supports_speed && (
            <Field label={`Speed: ${speed.toFixed(2)}×`}>
              <input
                type="range" min={0.5} max={1.5} step={0.05}
                value={speed} onChange={(e) => setSpeed(parseFloat(e.target.value))}
                className="w-full accent-indigo-400"
              />
            </Field>
          )}
        </div>
      )}

      {providersError && (
        <div className="card border-amber-400/30 bg-amber-500/5 text-amber-200">
          <div className="flex items-start gap-2">
            <AlertTriangle size={16} className="mt-0.5" />
            Could not load voice providers. Is the backend running?
          </div>
        </div>
      )}

      {/* The "call screen" */}
      <div className="card relative overflow-hidden p-0">
        <div className="flex flex-col items-center justify-center gap-4 px-6 pb-2 pt-8">
          {/* Avatar with pulse rings */}
          <div className="relative flex h-32 w-32 items-center justify-center">
            <span
              className={cn(
                "absolute inset-0 rounded-full bg-indigo-500/20 blur-2xl",
                (callState === "agent_speaking" || callState === "recording") &&
                  "animate-[pulse_1.4s_ease-in-out_infinite]"
              )}
            />
            <span
              className={cn(
                "absolute inset-2 rounded-full border-2 border-indigo-400/30",
                callState === "agent_speaking" && "animate-[ping_1.6s_ease-out_infinite]"
              )}
            />
            <div className="relative z-10 flex h-24 w-24 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 via-fuchsia-500 to-cyan-400 text-3xl font-semibold text-white shadow-2xl ring-4 ring-white/10">
              {RECRUITER.slice(0, 1)}
            </div>
          </div>

          <div className="text-center">
            <div className="text-xl font-semibold tracking-tight text-white">{RECRUITER}</div>
            <div className="text-xs text-white/50">{COMPANY} · AI Recruiter</div>
          </div>

          <div className="flex items-center gap-3 text-xs text-white/60">
            <span
              className={cn(
                "inline-block h-2 w-2 rounded-full",
                onCall ? "bg-emerald-400" : "bg-white/30",
                callState === "agent_speaking" && "animate-pulse"
              )}
            />
            <span>{statusLabel}</span>
            {onCall && <span className="text-white/30">· {fmtDuration(elapsedSeconds)}</span>}
          </div>
        </div>

        {/* Pre-call: candidate name input */}
        {!onCall && (
          <div className="mx-auto mt-2 max-w-md px-6 pb-2">
            <Field label="Your name" hint="Optional — used in the recruiter's opening line.">
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Rohit Sharma"
                className={inputClass}
                onKeyDown={(e) => { if (e.key === "Enter") startCall(); }}
              />
            </Field>
          </div>
        )}

        {/* Action buttons */}
        <div className="flex flex-col items-center gap-4 px-6 pb-8 pt-6">
          {!onCall ? (
            <button
              type="button"
              onClick={startCall}
              disabled={!voiceId || callState !== "idle"}
              className="inline-flex h-16 w-16 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-green-400 text-white shadow-xl transition hover:scale-105 disabled:cursor-not-allowed disabled:opacity-50"
              aria-label="Start call"
            >
              <Phone size={26} />
            </button>
          ) : (
            <div className="flex items-center gap-8">
              {/* Mic toggle */}
              <button
                type="button"
                onClick={() => {
                  if (callState === "recording") stopRecording();
                  else if (callState === "agent_speaking") interruptAndListen();
                  else if (canTalk) startRecording();
                }}
                disabled={callState === "transcribing" || callState === "thinking" || callState === "connecting"}
                className={cn(
                  "relative inline-flex h-20 w-20 items-center justify-center rounded-full text-white shadow-xl transition",
                  callState === "recording"
                    ? "bg-rose-500 ring-4 ring-rose-400/40 hover:bg-rose-400"
                    : callState === "agent_speaking"
                    ? "bg-white/15 ring-2 ring-white/20 hover:bg-white/20"
                    : "bg-indigo-500 hover:bg-indigo-400",
                  (callState === "transcribing" || callState === "thinking" || callState === "connecting") &&
                    "cursor-not-allowed opacity-60"
                )}
                aria-label={callState === "recording" ? "Stop recording" : "Talk"}
              >
                {callState === "recording" ? (
                  <>
                    <Mic size={28} />
                    <span className="absolute -inset-1 rounded-full ring-2 ring-rose-400/60 animate-ping" />
                  </>
                ) : callState === "transcribing" || callState === "thinking" || callState === "connecting" ? (
                  <Loader2 size={26} className="animate-spin" />
                ) : callState === "agent_speaking" ? (
                  <StopCircle size={26} />
                ) : (
                  <Mic size={28} />
                )}
              </button>

              {/* End call */}
              <button
                type="button"
                onClick={endCall}
                className="inline-flex h-14 w-14 items-center justify-center rounded-full bg-rose-600 text-white shadow-lg transition hover:bg-rose-500"
                aria-label="End call"
              >
                <PhoneOff size={20} />
              </button>
            </div>
          )}

          {onCall && (
            <div className="text-[11px] text-white/40">
              {callState === "agent_speaking"
                ? "Tap mic to interrupt and speak"
                : callState === "recording"
                ? "Tap mic to send"
                : "Tap mic to start your reply"}
            </div>
          )}
        </div>
      </div>

      {/* Live transcript */}
      <div className="card p-0">
        <button
          type="button"
          onClick={() => setShowTranscript((v) => !v)}
          className="flex w-full items-center justify-between px-4 py-3 text-xs text-white/60 transition hover:bg-white/5"
        >
          <span className="inline-flex items-center gap-2">
            <Volume2 size={12} />
            Live transcript · {history.length} message{history.length === 1 ? "" : "s"}
          </span>
          {showTranscript ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>
        {showTranscript && (
          <div ref={transcriptRef} className="flex max-h-[40vh] flex-col gap-2 overflow-y-auto border-t border-white/10 px-4 py-3 text-sm">
            {history.length === 0 ? (
              <div className="text-xs text-white/30">Transcript will appear here once the call starts.</div>
            ) : (
              history.map((m, i) => (
                <div
                  key={i}
                  className={cn(
                    "max-w-[85%] rounded-xl px-3 py-1.5 leading-relaxed",
                    m.role === "model"
                      ? "self-start bg-white/10 text-white/85"
                      : "self-end bg-indigo-500/90 text-white"
                  )}
                >
                  <div className="mb-0.5 text-[10px] uppercase tracking-wide text-white/40">
                    {m.role === "model" ? RECRUITER : "You"}
                  </div>
                  <div className="whitespace-pre-wrap text-sm">{m.text}</div>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Hidden audio for TTS playback */}
      <audio ref={audioRef} className="hidden" />
    </div>
  );
}

// ─── Helpers ─────────────────────────────────────────────────────────────

function fmtDuration(secs: number): string {
  const m = Math.floor(secs / 60).toString().padStart(2, "0");
  const s = (secs % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}

const selectClass =
  "w-full rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-sm text-white outline-none transition focus:border-indigo-400/60 focus:ring-2 focus:ring-indigo-400/20";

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

async function extractBlobError(e: any): Promise<string> {
  const errData = e?.response?.data;
  if (errData instanceof Blob) {
    try {
      const txt = await errData.text();
      const parsed = JSON.parse(txt);
      return parsed?.detail || txt;
    } catch {
      return "Synthesis failed";
    }
  }
  if (errData?.detail) return errData.detail;
  if (e?.message) return e.message;
  return "Synthesis failed";
}
