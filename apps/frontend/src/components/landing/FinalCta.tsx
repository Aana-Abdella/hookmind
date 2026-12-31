import Link from 'next/link';
import { ArrowRight, Check, Sparkles } from 'lucide-react';

import { Magnetic } from './motion';

const trust = ['No credit card', 'Set up in minutes', 'Cancel anytime'];

export function FinalCta() {
  return (
    <section aria-label="Get started" className="relative mx-auto w-full max-w-6xl px-5 pb-20 sm:px-6 lg:pb-28">
      <RevealPanel />
    </section>
  );
}

function RevealPanel() {
  return (
    <div className="relative overflow-hidden rounded-[2rem] border border-white/10 bg-gradient-to-b from-slate-900/90 to-slate-950/90 px-6 py-16 text-center sm:px-12 lg:py-24">
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <div className="absolute left-1/2 top-0 h-[22rem] w-[22rem] -translate-x-1/2 -translate-y-1/3 rounded-full bg-crimson-500/25 blur-3xl" />
        <div className="absolute left-1/3 bottom-0 h-72 w-72 rounded-full bg-gold-400/15 blur-3xl" />
        <div className="absolute inset-0 bg-grid bg-grid-fade opacity-40" />
      </div>

      <div className="relative mx-auto max-w-2xl">
        <span className="inline-flex items-center gap-2 rounded-full border border-gold-400/30 bg-gold-400/10 px-4 py-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-gold-200">
          <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
          Ready when you are
        </span>
        <h2 className="mt-6 text-3xl font-extrabold tracking-tight sm:text-4xl lg:text-5xl">
          Ready for your next webhook?
        </h2>
        <p className="mx-auto mt-4 max-w-xl text-base leading-relaxed text-slate-400 lg:text-lg">
          Create a workflow, attach your endpoint, and send a signed test event. FlowForge handles the
          rest.
        </p>
        <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
          <Magnetic>
            <Link
              href="/register"
              className="group inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-crimson-500 to-primary-500 px-7 py-4 text-base font-semibold text-white shadow-glow transition-all hover:brightness-110"
            >
              Start free
              <ArrowRight
                className="h-5 w-5 transition-transform group-hover:translate-x-1"
                aria-hidden="true"
              />
            </Link>
          </Magnetic>
          <Magnetic strength={0.18}>
            <Link
              href="/documentation"
              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-7 py-4 text-base font-semibold text-slate-200 transition-colors hover:border-white/25 hover:bg-white/10"
            >
              Read the docs
            </Link>
          </Magnetic>
        </div>
        <ul className="mt-8 flex flex-wrap items-center justify-center gap-x-6 gap-y-3 text-sm text-slate-400">
          {trust.map((item) => (
            <li key={item} className="flex items-center gap-2">
              <Check className="h-4 w-4 text-gold-400" aria-hidden="true" />
              {item}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
