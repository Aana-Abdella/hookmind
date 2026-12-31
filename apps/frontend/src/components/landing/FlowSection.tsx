import Link from 'next/link';
import { ArrowRight, Check, ShieldCheck, Zap } from 'lucide-react';

import { Reveal } from './motion';

const steps = [
  {
    title: 'Create a workflow',
    desc: 'Add the HTTP steps your integration needs and define the data each step receives.',
  },
  {
    title: 'Attach a webhook',
    desc: 'FlowForge gives the workflow a public endpoint and a signing secret.',
  },
  {
    title: 'Point your service at it',
    desc: 'Send signed requests. The worker executes the workflow and logs every step.',
  },
];

export function FlowSection() {
  return (
    <section id="how" aria-labelledby="how-heading" className="relative border-y border-white/5 bg-slate-900/30">
      <div className="mx-auto w-full max-w-7xl px-5 py-20 sm:px-6 lg:py-28">
        <div className="grid items-start gap-14 lg:grid-cols-[0.9fr_1.1fr] lg:gap-16">
          <div>
            <Reveal>
              <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gold-300/80">How it works</p>
            </Reveal>
            <Reveal delay={0.06}>
              <h2 id="how-heading" className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">
                From event to execution in three steps
              </h2>
            </Reveal>
            <Reveal delay={0.12}>
              <p className="mt-4 max-w-md text-base leading-relaxed text-slate-400">
                You keep your own services. FlowForge sits between the event and the work.
              </p>
            </Reveal>

            <ol className="relative mt-10 space-y-4">
              {steps.map((step, index) => (
                <Reveal key={step.title} delay={index * 0.08}>
                  <li className="relative flex gap-4">
                    {index < steps.length - 1 && (
                      <span
                        aria-hidden="true"
                        className="absolute left-[15px] top-8 h-[calc(100%-2rem)] w-px bg-gradient-to-b from-gold-400/50 to-transparent"
                      />
                    )}
                    <span className="relative z-10 grid h-8 w-8 shrink-0 place-items-center rounded-full border border-gold-400/40 bg-gold-400/15 text-xs font-bold text-gold-300">
                      {index + 1}
                    </span>
                    <div className="flex-1 rounded-2xl border border-white/10 bg-slate-950/60 p-5 transition-colors hover:border-white/20">
                      <h3 className="font-semibold text-white">{step.title}</h3>
                      <p className="mt-1 text-sm leading-relaxed text-slate-400">{step.desc}</p>
                    </div>
                  </li>
                </Reveal>
              ))}
            </ol>
          </div>

          <Reveal delay={0.12}>
            <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-slate-950/80 shadow-2xl shadow-black/50">
              <div aria-hidden="true" className="pointer-events-none absolute -top-20 right-0 h-64 w-64 rounded-full bg-crimson-500/20 blur-3xl" />
              <div className="flex items-center gap-2 border-b border-white/10 px-4 py-3">
                <span className="h-2.5 w-2.5 rounded-full bg-crimson-400/80" />
                <span className="h-2.5 w-2.5 rounded-full bg-gold-400/80" />
                <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
                <span className="ml-2 font-mono text-xs text-slate-400">signed request</span>
                <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-400/10 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
                  <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                  verified
                </span>
              </div>

              <pre className="overflow-x-auto p-5 font-mono text-[13px] leading-6 text-slate-300">
                <code>
                  <span className="text-slate-500">curl</span> <span className="text-gold-300">-X POST</span>{' '}
                  <span className="text-slate-200">https://api.flowforge.dev/api/webhook/ord_123</span>
                  {'\n'}
                  {'  '}
                  <span className="text-slate-500">-H</span>{' '}
                  <span className="text-slate-400">&apos;Content-Type: application/json&apos;</span>
                  {'\n'}
                  {'  '}
                  <span className="text-slate-500">-H</span>{' '}
                  <span className="text-slate-400">&apos;X-Flowforge-Timestamp: 1735689600&apos;</span>
                  {'\n'}
                  {'  '}
                  <span className="text-slate-500">-H</span>{' '}
                  <span className="text-slate-400">&apos;X-Flowforge-Signature: sha256=…&apos;</span>
                  {'\n'}
                  {'  '}
                  <span className="text-slate-500">-d</span>{' '}
                  <span className="text-slate-400">
                    &apos;{"{"}&quot;event&quot;:&quot;order.created&quot;,&quot;orderId&quot;:&quot;ord_123&quot;{"}"}&apos;
                  </span>
                  {'\n\n'}
                  <span className="inline-flex items-center gap-2">
                    <span
                      aria-hidden="true"
                      className="inline-block h-4 w-2 translate-y-[2px] bg-gold-400/80 align-middle animate-pulse"
                    />
                    <span className="text-emerald-300">202 Accepted</span>{' '}
                    <span className="text-slate-500">·</span>{' '}
                    <span className="text-slate-400">execution queued</span>
                  </span>
                  {'\n'}
                  <span className="text-slate-500">
                    <Check className="mr-1 inline h-3.5 w-3.5" aria-hidden="true" />
                    signature verified · dedupe key set · queued in Redis
                  </span>
                </code>
              </pre>

              <div className="flex flex-wrap items-center gap-2 border-t border-white/10 bg-black/20 px-4 py-3">
                <span className="inline-flex items-center gap-1.5 rounded-md bg-gold-400/10 px-2 py-1 font-mono text-[11px] text-gold-300">
                  <Zap className="h-3 w-3" aria-hidden="true" />
                  signed
                </span>
                <span className="rounded-md border border-white/10 px-2 py-1 font-mono text-[11px] text-slate-400">
                  ts-1735689600
                </span>
                <span className="rounded-md border border-white/10 px-2 py-1 font-mono text-[11px] text-slate-400">
                  sha256=9f2c…
                </span>
                <Link
                  href="/documentation"
                  className="ml-auto inline-flex items-center gap-1.5 text-xs font-medium text-slate-400 transition-colors hover:text-white"
                >
                  Read the spec
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </div>
          </Reveal>
        </div>
      </div>
    </section>
  );
}
