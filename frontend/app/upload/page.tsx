"use client";

import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { endpoints } from "@/lib/api";
import { FileUp, CheckCircle2, AlertTriangle } from "lucide-react";
import { toast } from "sonner";

type Result = { inserted: number; duplicates: number; rejected: number; invalid_rows: any[]; upserted_ids: string[] } | null;

export default function UploadPage() {
  const [result, setResult] = useState<Result>(null);
  const [busy, setBusy] = useState(false);

  const onDrop = useCallback(async (files: File[]) => {
    const file = files[0];
    if (!file) return;
    setBusy(true);
    try {
      const res = await endpoints.candidates.upload(file);
      setResult(res);
      toast.success(`Imported ${res.inserted} candidates`);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Upload failed");
    } finally {
      setBusy(false);
    }
  }, []);

  const handleQueueAll = async () => {
    if (!result?.upserted_ids?.length) return;
    try {
      const res = await endpoints.calls.queue(result.upserted_ids);
      toast.success(`Queued ${res.queued_count} candidates for calling!`);
    } catch (e: any) {
      toast.error(e?.response?.data?.detail || "Failed to queue calls");
    }
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      "text/csv": [".csv"],
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
      "application/vnd.ms-excel": [".xls"],
    },
    maxFiles: 1,
    disabled: busy,
  });

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <div className="text-sm text-white/50">Candidates</div>
        <h1 className="text-3xl font-semibold tracking-tight">Upload CSV or Excel</h1>
        <p className="mt-1 text-sm text-white/60">
          Only two columns are required:{" "}
          <code className="rounded bg-white/10 px-1.5 py-0.5">name</code> and{" "}
          <code className="rounded bg-white/10 px-1.5 py-0.5">phone</code> (E.164, e.g. +919876543210).
          Optional columns (added if present): email, experience_years, current_role, notes, source.
        </p>
      </header>

      <div
        {...getRootProps()}
        className={`card flex cursor-pointer flex-col items-center justify-center gap-3 border-dashed py-16 text-center transition ${
          isDragActive ? "border-indigo-400 bg-indigo-500/10" : "border-white/20 hover:bg-white/5"
        }`}
      >
        <input {...getInputProps()} />
        <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white shadow-xl">
          <FileUp size={22} />
        </div>
        <div className="text-base font-medium">
          {isDragActive ? "Drop the file here" : "Drag & drop your CSV or Excel file, or click to browse"}
        </div>
        <div className="text-xs text-white/50">.csv, .xlsx or .xls — up to a few thousand rows</div>
        {busy && <div className="text-xs text-white/70">Uploading…</div>}
      </div>

      {result && (
        <div className="card">
          <div className="flex items-center gap-2 text-emerald-300">
            <CheckCircle2 size={18} />
            <div className="font-medium">Imported {result.inserted} new candidates</div>
          </div>
          {result.duplicates > 0 && (
            <div className="mt-2 flex items-center gap-2 text-indigo-300">
              <CheckCircle2 size={18} />
              <div className="font-medium">Updated {result.duplicates} duplicate candidates</div>
            </div>
          )}
          {result.rejected > 0 && (
            <div className="mt-3 flex items-start gap-2 text-amber-200">
              <AlertTriangle size={16} className="mt-0.5" />
              <div>
                <div className="text-sm font-medium">{result.rejected} rows were rejected</div>
                <div className="mt-1 text-xs text-white/60">
                  Reason is usually invalid/missing phone or missing name. First few below.
                </div>
                <pre className="mt-2 max-h-64 overflow-auto rounded-xl border border-white/10 bg-black/30 p-3 text-xs text-white/70">
                  {JSON.stringify(result.invalid_rows.slice(0, 10), null, 2)}
                </pre>
              </div>
            </div>
          )}
          <div className="mt-5 flex items-center gap-3">
            <button onClick={handleQueueAll} className="btn-primary" disabled={!result.upserted_ids?.length}>
              Queue All Calls (One by One)
            </button>
            <a href="/candidates" className="btn-ghost">
              Review candidates →
            </a>
          </div>
        </div>
      )}

      <div className="card text-sm">
        <div className="mb-2 font-medium">Minimum example (CSV or first sheet of Excel)</div>
        <pre className="overflow-x-auto rounded-lg bg-black/40 p-3 text-xs text-white/70">
{`name,phone
Rohit Sharma,+919876543210
Anita Verma,+919812345678
Vikram Rao,+919900011223`}
        </pre>
        <div className="mt-3 mb-1 text-xs font-medium text-white/60">With optional columns</div>
        <pre className="overflow-x-auto rounded-lg bg-black/40 p-3 text-xs text-white/70">
{`name,phone,email,experience_years,current_role,notes
Rohit Sharma,+919876543210,rohit@example.com,1.5,Customer Associate,Worked at a BPO in Pune`}
        </pre>
      </div>
    </div>
  );
}
