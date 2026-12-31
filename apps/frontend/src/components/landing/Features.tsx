import Image from 'next/image';
import { BarChart3, Check, EyeOff, ServerCog, ShieldCheck } from 'lucide-react';

import { Reveal, TiltCard } from './motion';

const tags = (items: string[]) => (
  <div className="flex flex-wrap gap-2">
    {items.map((item) => (
      <span
        key={item}
        className="rounded-md border border-white/10 bg-white/5 px-2 py-1 font-mono text-[11px] text-slate-300"
      >
        {item}
      </span>
    ))}
  </div>
);

export function Features() {
  return (
    <section id="features" aria-labelledby="features-heading" className="relative mx-auto w-full max-w-7xl px-5 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-2xl text-center">
        <Reveal>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gold-300/80">What it does</p>
        </Reveal>
        <Reveal delay={0.08}>
          <h2 id="features-heading" className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl lg:text-5xl">
            A dependable pipeline for event-driven work
          </h2>
        </Reveal>
        <Reveal delay={0.16}>
          <p className="mt-4 text-base leading-relaxed text-slate-400 lg:text-lg">
            No hidden magic. You define the steps, FlowForge handles delivery, retries at the transport
            layer, and observability — with a workflow you can actually reason about.
          </p>
        </Reveal>
      </div>

      <div className="mt-14 grid gap-5 md:grid-cols-2 lg:mt-20 lg:grid-cols-3">
        <Reveal className="md:col-span-2 lg:col-span-2">
          <TiltCard max={8} className="relative h-full overflow-hidden rounded-3xl border border-white/10 bg-slate-900/60">
            <Image
              src="/images/dashboard.jpg"
              alt=""
              fill
              sizes="(max-width: 1024px) 100vw, 640px"
              className="object-cover opacity-35"
            />
            <div className="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/75 to-slate-950/40" />
            <div className="relative flex h-full flex-col justify-between p-6 sm:p-8">
              <div>
                <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-gold-400/15 text-gold-300 ring-1 ring-inset ring-gold-400/25">
                  <BarChart3 className="h-5 w-5" aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-xl font-semibold text-white">Observability that stays readable</h3>
                <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-300">
                  Every run records per-step status, duration, and redacted errors. Response bodies never
                  land in your history, so logs stay useful without leaking payloads.
                </p>
              </div>
              <div className="mt-6 space-y-2 rounded-xl border border-white/10 bg-slate-950/70 p-3 font-mono text-[12px] backdrop-blur">
                {[
                  { t: 'step 1/3', d: 'POST /orders', s: '201 · 184ms', ok: true },
                  { t: 'step 2/3', d: 'POST /notify', s: '200 · 92ms', ok: true },
                  { t: 'step 3/3', d: 'UPDATE warehouse', s: '200 · 61ms', ok: true },
                ].map((row) => (
                  <div key={row.d} className="flex items-center justify-between gap-4 text-slate-300">
                    <span className="flex items-center gap-2">
                      <span className="text-gold-300/80">{row.t}</span>
                      <span className="text-slate-400">{row.d}</span>
                    </span>
                    <span className="flex items-center gap-2">
                      <span className={row.ok ? 'text-emerald-300' : 'text-slate-500'}>
                        {row.ok ? '✓' : '·'}
                      </span>
                      <span className="text-slate-500">{row.s}</span>
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </TiltCard>
        </Reveal>

        <Reveal>
          <TiltCard max={10} className="flex h-full flex-col rounded-3xl border border-white/10 bg-slate-900/50 p-6">
            <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-crimson-400/15 text-crimson-300 ring-1 ring-inset ring-crimson-400/25">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </span>
            <h3 className="mt-4 text-lg font-semibold text-white">Signed &amp; replay-safe</h3>
            <p className="mt-2 flex-1 text-sm leading-relaxed text-slate-400">
              HMAC-SHA256 verification, a timestamp window, and stable event IDs de-duplicate retries
              so the same event never runs twice.
            </p>
            <div className="mt-4">{tags(['HMAC-SHA256', 'replay window', 'dedupe'])}</div>
          </TiltCard>
        </Reveal>

        <Reveal>
          <TiltCard max={10} className="flex h-full flex-col rounded-3xl border border-white/10 bg-slate-900/50 p-6">
            <span className="inline-flex h-11 w-11 items-center justify-center rounded-xl bg-gold-400/15 text-gold-300 ring-1 ring-inset ring-gold-400/25">
              <EyeOff className="h-5 w-5" aria-hidden="true" />
            </span>
            <h3 className="mt-4 text-lg font-semibold text-white">Secrets stay redacted</h3>
            <p className="mt-2 flex-1 text-sm leading-relaxed text-slate-400">
              Signing keys and response bodies are never logged. Failed attempts are recorded without
              raw payloads, so incident reviews stay safe by default.
            </p>
            <div className="mt-4">{tags(['encrypted at rest', 'redacted logs'])}</div>
          </TiltCard>
        </Reveal>

        <Reveal className="md:col-span-2 lg:col-span-2">
          <TiltCard max={8} className="relative h-full overflow-hidden rounded-3xl border border-white/10 bg-slate-900/60">
            <div className="relative h-full p-6 sm:p-8">
              <div className="flex items-start gap-4">
                <span className="inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary-400/15 text-primary-300 ring-1 ring-inset ring-primary-400/25">
                  <ServerCog className="h-5 w-5" aria-hidden="true" />
                </span>
                <div>
                  <h3 className="text-xl font-semibold text-white">Resilient, observable runs</h3>
                  <p className="mt-2 max-w-md text-sm leading-relaxed text-slate-300">
                    A Redis queue keeps slow endpoints off the request path, workers process in order, and
                    per-workflow rate limits protect your endpoints from floods.
                  </p>
                </div>
              </div>
              <div className="mt-6 grid gap-2 sm:grid-cols-2">
                {[
                  { label: 'Queue', value: 'Redis / Celery', ok: true },
                  { label: 'Body limit', value: '1 MiB before parse', ok: true },
                  { label: 'Rate limits', value: 'per-workflow', ok: true },
                  { label: 'Retries', value: 'accounted & visible', ok: true },
                ].map((item) => (
                  <div
                    key={item.label}
                    className="flex items-center justify-between gap-3 rounded-lg border border-white/10 bg-black/25 px-3 py-2"
                  >
                    <span className="text-xs text-slate-400">{item.label}</span>
                    <span className="flex items-center gap-1.5 font-mono text-[11px] text-slate-300">
                      <Check className="h-3.5 w-3.5 text-emerald-300" aria-hidden="true" />
                      {item.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </TiltCard>
        </Reveal>
      </div>
    </section>
  );
}
