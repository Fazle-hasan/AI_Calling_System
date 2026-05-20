"use client";

import { useQuery } from "@tanstack/react-query";
import { KPI } from "@/components/KPI";
import { endpoints } from "@/lib/api";
import Link from "next/link";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  BarChart,
  Bar,
  Legend,
} from "recharts";
import { ArrowRight, PhoneCall, TrendingUp } from "lucide-react";

export default function DashboardPage() {
  const summary = useQuery({
    queryKey: ["summary"],
    queryFn: endpoints.analytics.summary,
    refetchInterval: 15_000,
  });
  const daily = useQuery({
    queryKey: ["daily"],
    queryFn: endpoints.analytics.daily,
    refetchInterval: 30_000,
  });

  const chartData = (daily.data ?? [])
    .slice()
    .reverse()
    .map((r: any) => ({
      day: new Date(r.day).toLocaleDateString("en-IN", { day: "2-digit", month: "short" }),
      calls: r.total_calls,
      leads: r.leads,
      hot: r.hot_leads,
      voice: r.voice_provider,
    }));

  const voiceBreakdown = Object.values(
    (daily.data ?? []).reduce((acc: any, r: any) => {
      const k = r.voice_provider || "unknown";
      acc[k] = acc[k] || { voice: k, calls: 0, leads: 0 };
      acc[k].calls += r.total_calls;
      acc[k].leads += r.leads;
      return acc;
    }, {})
  );

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-sm text-white/50">Overview</div>
          <h1 className="text-3xl font-semibold tracking-tight">
            Hiring campaign dashboard
          </h1>
        </div>
        <Link href="/candidates" className="btn-primary">
          <PhoneCall size={16} />
          Start calling
          <ArrowRight size={14} />
        </Link>
      </div>

      <section className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <KPI
          label="Candidates"
          value={summary.data?.candidates_total ?? "—"}
          hint={`${summary.data?.candidates_new ?? 0} new`}
          accent="cyan"
        />
        <KPI
          label="Calls completed"
          value={summary.data?.calls_completed ?? "—"}
          hint={`${summary.data?.calls_total ?? 0} total`}
          accent="indigo"
        />
        <KPI
          label="Leads"
          value={summary.data?.leads_total ?? "—"}
          hint={`${summary.data?.leads_high ?? 0} hot · ${summary.data?.leads_medium ?? 0} warm`}
          accent="emerald"
        />
        <KPI
          label="Conversion"
          value={
            summary.data && summary.data.calls_completed
              ? `${Math.round(
                  (summary.data.leads_total / summary.data.calls_completed) * 100
                )}%`
              : "—"
          }
          hint="leads / completed calls"
          accent="amber"
        />
      </section>

      <section className="card">
        <div className="mb-4 flex items-center gap-2 text-sm font-medium">
          <TrendingUp size={16} className="text-cyan-400" />
          Daily volume
        </div>
        <div className="h-64">
          <ResponsiveContainer>
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
              <XAxis dataKey="day" stroke="#9aa3c7" fontSize={12} />
              <YAxis stroke="#9aa3c7" fontSize={12} />
              <Tooltip
                contentStyle={{
                  background: "#1a2348",
                  border: "1px solid rgba(255,255,255,0.1)",
                  borderRadius: 12,
                }}
              />
              <Legend />
              <Line type="monotone" dataKey="calls" stroke="#6366f1" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="leads" stroke="#22c55e" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="hot" stroke="#f59e0b" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="card">
        <div className="mb-4 text-sm font-medium">Voice A/B — calls vs leads</div>
        <div className="h-56">
          <ResponsiveContainer>
            <BarChart data={voiceBreakdown as any}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.08)" />
              <XAxis dataKey="voice" stroke="#9aa3c7" fontSize={12} />
              <YAxis stroke="#9aa3c7" fontSize={12} />
              <Tooltip
                contentStyle={{
                  background: "#1a2348",
                  border: "1px solid rgba(255,255,255,0.1)",
                  borderRadius: 12,
                }}
              />
              <Legend />
              <Bar dataKey="calls" fill="#6366f1" radius={[8, 8, 0, 0]} />
              <Bar dataKey="leads" fill="#22d3ee" radius={[8, 8, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
