import axios from "axios";

export const baseURL =
  process.env.NEXT_PUBLIC_API_URL ||
  (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:8000` : "http://localhost:8000");

export const api = axios.create({ baseURL });

export type Candidate = {
  id: string;
  name: string;
  phone: string;
  email?: string | null;
  experience_years?: number | null;
  current_role?: string | null;
  notes?: string | null;
  status: "new" | "queued" | "calling" | "called" | "do_not_call" | "invalid" | "error" | "no_answer";
  call_attempts: number;
  last_called_at?: string | null;
  created_at: string;
};

export type Call = {
  id: string;
  candidate_id: string | null;
  provider_call_id?: string | null;
  direction: "outbound" | "inbound";
  from_number?: string | null;
  to_number?: string | null;
  status: string;
  voice_provider: "smallest" | "deepgram";
  started_at?: string | null;
  answered_at?: string | null;
  ended_at?: string | null;
  duration_seconds?: number | null;
  hangup_cause?: string | null;
  recording_url?: string | null;
  created_at: string;
  candidates?: { name: string; phone: string } | null;
};

export type TranscriptRow = {
  id: string;
  call_id: string;
  role: "agent" | "candidate" | "system";
  content: string;
  timestamp: string;
};

export type Lead = {
  id: string;
  call_id: string;
  candidate_id: string;
  is_lead: boolean;
  interest_level: "high" | "medium" | "low" | "not_interested" | "unclear";
  sentiment?: "positive" | "neutral" | "negative" | null;
  experience_years?: number | null;
  current_ctc?: string | null;
  expected_ctc?: string | null;
  notice_period?: string | null;
  current_location?: string | null;
  willing_to_relocate?: boolean | null;
  shift_preference?: string | null;
  languages_spoken?: string[] | null;
  key_objections?: string[] | null;
  next_action?: string | null;
  callback_at?: string | null;
  summary?: string | null;
  confidence?: number | null;
  created_at: string;
  candidates?: { name: string; phone: string; email?: string | null };
  calls?: { created_at: string; duration_seconds?: number | null; voice_provider: string };
};

export type Summary = {
  candidates_total: number;
  candidates_new: number;
  candidates_called: number;
  calls_total: number;
  calls_completed: number;
  leads_total: number;
  leads_high: number;
  leads_medium: number;
};

export const endpoints = {
  candidates: {
    list: (params?: { status?: string; search?: string; limit?: number; offset?: number }) =>
      api.get<{ items: Candidate[] }>("/candidates", { params }).then((r) => r.data.items),
    get: (id: string) =>
      api.get<{ candidate: Candidate; calls: Call[] }>(`/candidates/${id}`).then((r) => r.data),
    patch: (id: string, patch: Partial<Candidate>) =>
      api.patch<Candidate>(`/candidates/${id}`, patch).then((r) => r.data),
    upload: (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      return api
        .post<{ inserted: number; rejected: number; invalid_rows: any[] }>("/candidates/upload", fd, {
          headers: { "Content-Type": "multipart/form-data" },
        })
        .then((r) => r.data);
    },
  },
  calls: {
    list: (params?: { candidate_id?: string; status?: string; limit?: number; offset?: number }) =>
      api.get<{ items: Call[] }>("/calls", { params }).then((r) => r.data.items),
    get: (id: string) =>
      api
        .get<{ call: Call; transcript: TranscriptRow[]; lead: Lead | null }>(`/calls/${id}`)
        .then((r) => r.data),
    trigger: (candidate_id: string, voice_provider?: "smallest" | "deepgram") =>
      api
        .post<{ id: string }>("/calls/trigger", { candidate_id, voice_provider })
        .then((r) => r.data),
    batchTrigger: (candidate_ids: string[], voice_provider?: "smallest" | "deepgram") =>
      api
        .post<{ results: any[] }>("/calls/batch", { candidate_ids, voice_provider })
        .then((r) => r.data),
    queue: (candidate_ids: string[]) =>
      api.post<{ queued_count: number }>("/calls/queue", { candidate_ids }).then((r) => r.data),
    quick: (name: string, phone: string, voice_provider?: "smallest" | "deepgram") =>
      api
        .post<{ call_id: string; candidate_id: string; provider_call_id?: string }>(
          "/calls/quick",
          { name, phone, voice_provider }
        )
        .then((r) => r.data),
    requalify: (id: string) => api.post<Lead>(`/calls/${id}/requalify`).then((r) => r.data),
  },
  chat: {
    start: (name?: string) =>
      api
        .post<{ conversation_id: string; opening: string }>("/chat/start", { name })
        .then((r) => r.data),
    message: (conversation_id: string, user_message: string) =>
      api
        .post<{
          conversation_id: string;
          reply: string;
          history: { role: "user" | "model"; text: string }[];
        }>("/chat/message", { conversation_id, user_message })
        .then((r) => r.data),
    end: (conversation_id: string) =>
      api.delete<{ ended: boolean }>(`/chat/${conversation_id}`).then((r) => r.data),
    transcribe: (blob: Blob, filename = "speech.webm") => {
      const fd = new FormData();
      fd.append("file", blob, filename);
      return api
        .post<{ text: string; bytes: number; mime_type: string }>("/chat/transcribe", fd, {
          headers: { "Content-Type": "multipart/form-data" },
        })
        .then((r) => r.data);
    },
  },
  tts: {
    voices: () =>
      api
        .get<{
          providers: Array<{
            id: "smallest" | "deepgram";
            label: string;
            configured: boolean;
            voices: { id: string; label: string }[];
            default_voice: string;
            supports_speed: boolean;
            languages: string[];
          }>;
        }>("/tts/voices")
        .then((r) => r.data.providers),
    previewBlob: (params: {
      provider: "smallest" | "deepgram";
      voice_id: string;
      text: string;
      speed?: number;
      language?: string;
      sample_rate?: number;
    }) =>
      api
        .post("/tts/preview", params, { responseType: "blob" })
        .then((r) => r.data as Blob),
  },
  leads: {
    list: (params?: { interest_level?: string; limit?: number }) =>
      api.get<{ items: Lead[] }>("/leads", { params }).then((r) => r.data.items),
  },
  analytics: {
    summary: () => api.get<Summary>("/analytics/summary").then((r) => r.data),
    daily: () => api.get<{ items: any[] }>("/analytics/daily").then((r) => r.data.items),
  },
  logs: {
    list: () =>
      api
        .get<{ files: Array<{ name: string; size_bytes: number; exists: boolean }> }>("/logs")
        .then((r) => r.data),
    tail: (name: string, lines = 200, grep?: string) =>
      api
        .get<{ name: string; count: number; lines?: string[]; items?: any[] }>(
          `/logs/${name}`,
          { params: { lines, grep } }
        )
        .then((r) => r.data),
    byCall: (callId: string) =>
      api
        .get<{ call_id: string; structured_events: any[]; app_log_lines: string[] }>(
          `/logs/by-call/${callId}`
        )
        .then((r) => r.data),
  },
};
