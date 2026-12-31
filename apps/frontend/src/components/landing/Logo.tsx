import Link from 'next/link';
import { Workflow } from 'lucide-react';

export function Logo({ className = '' }: { className?: string }) {
  return (
    <Link
      href="/"
      className={`group inline-flex items-center gap-2.5 ${className}`}
      aria-label="FlowForge — home"
    >
      <span className="relative grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-crimson-400 via-primary-500 to-gold-500 shadow-glow ring-1 ring-inset ring-white/25 transition-transform duration-300 group-hover:scale-105 group-hover:-rotate-3">
        <Workflow className="h-5 w-5 text-white" strokeWidth={2.4} aria-hidden="true" />
      </span>
      <span className="text-[1.05rem] font-semibold tracking-tight">
        Flow<span className="text-gradient-gold">Forge</span>
      </span>
    </Link>
  );
}
