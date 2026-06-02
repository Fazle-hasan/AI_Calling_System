"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LayoutDashboard, Users, Phone, PhoneCall, Sparkles, Upload, ScrollText, Volume2 } from "lucide-react";
import { cn } from "@/lib/utils";

const nav = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/candidates", label: "Candidates", icon: Users },
  { href: "/call", label: "Quick Call", icon: PhoneCall },
  { href: "/calls", label: "Calls", icon: Phone },
  { href: "/voice", label: "Voice Test", icon: Volume2 },
  { href: "/leads", label: "Leads", icon: Sparkles },
  { href: "/upload", label: "Upload", icon: Upload },
  { href: "/logs", label: "Logs", icon: ScrollText },
];

export function Sidebar() {
  const path = usePathname();
  return (
    <aside className="hidden w-64 shrink-0 border-r border-white/10 bg-black/20 px-4 py-6 md:block">
      <div className="mb-8 flex items-center gap-2 px-2">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 text-white shadow-lg">
          <Phone size={18} />
        </div>
        <div>
          <div className="text-sm font-semibold tracking-tight">AI Caller</div>
          <div className="text-xs text-white/50">BPO hiring ops</div>
        </div>
      </div>
      <nav className="space-y-1">
        {nav.map((n) => {
          const active = path === n.href || (n.href !== "/" && path?.startsWith(n.href + "/"));
          const Icon = n.icon;
          return (
            <Link
              key={n.href}
              href={n.href as any}
              className={cn(
                "flex items-center gap-3 rounded-xl px-3 py-2 text-sm text-white/70 transition hover:bg-white/5 hover:text-white",
                active && "bg-white/10 text-white ring-1 ring-white/15"
              )}
            >
              <Icon size={16} />
              {n.label}
            </Link>
          );
        })}
      </nav>
      <div className="mt-10 rounded-xl border border-white/10 bg-white/5 p-3 text-xs text-white/60">
        <div className="mb-1 font-semibold text-white/80">Tip</div>
        Trial both voices (Smallest.ai & Deepgram Aura) on the first batch of
        50 calls to see which converts better.
      </div>
    </aside>
  );
}
