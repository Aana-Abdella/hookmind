'use client';

import Image from 'next/image';
import Link from 'next/link';
import { motion, useReducedMotion } from 'framer-motion';
import {
  ArrowRight,
  Check,
  Clock,
  Play,
  ShieldCheck,
  Sparkles,
  Zap,
} from 'lucide-react';

import { AnimatedHeadline, Magnetic } from './motion';

const trust = ['HMAC-SHA256 signatures', 'Event de-duplication', 'Secrets redacted'];

const steps = [
  { label: 'Webhook received', detail: 'order.created · signature verified', success: true },
  { label: 'POST /orders', detail: '201 Created · 184ms', success: true },
  { label: 'POST /notify', detail: '200 OK · 92ms', success: true },
];

const stagger = {
  hidden: {},
  visible: { transition: { staggerChildren: 0.09, delayChildren: 0.12 } },
};

const fadeUp = {
  hidden: { opacity: 0, y: 22 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.65, ease: [0.22, 1, 0.36, 1] } },
};

export function Hero() {
  const reduce = useReducedMotion();

  return (
    <section className="relative overflow-hidden">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-grid bg-grid-fade opacity-60"
      />
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <motion.div
          initial={false}
          animate={reduce ? undefined : { scale: [1, 1.12, 1], opacity: [0.5, 0.85, 0.5] }}
          transition={{ duration: 14, repeat: Infinity, ease: 'easeInOut' }}
          className="absolute -left-32 -top-40 h-[34rem] w-[34rem] rounded-full bg-crimson-500/25 blur-3xl"
        />
        <motion.div
          initial={false}
          animate={reduce ? undefined : { scale: [1.1, 1, 1.1], opacity: [0.4, 0.75, 0.4] }}
          transition={{ duration: 18, repeat: Infinity, ease: 'easeInOut' }}
          className="absolute -right-24 top-10 h-[30rem] w-[30rem] rounded-full bg-gold-400/15 blur-3xl"
        />
        <motion.div
          initial={false}
          animate={reduce ? undefined : { y: [0, -20, 0] }}
          transition={{ duration: 12, repeat: Infinity, ease: 'easeInOut' }}
          className="absolute left-1/2 top-1/3 h-[24rem] w-[24rem] -translate-x-1/2 rounded-full bg-violet-500/10 blur-3xl"
        />
      </div>

      <div className="relative mx-auto w-full max-w-7xl px-5 pb-16 pt-14 sm:px-6 lg:pb-24 lg:pt-20">
        <div className="grid items-center gap-14 lg:grid-cols-[1.03fr_0.97fr] lg:gap-16">
          <motion.div
            variants={stagger}
            initial={reduce ? false : 'hidden'}
            animate={reduce ? undefined : 'visible'}
            className="space-y-8"
          >
            <motion.div variants={fadeUp}>
              <span className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-4 py-1.5 text-xs font-semibold uppercase tracking-[0.14em] text-slate-300 backdrop-blur">
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-gold-400 opacity-75" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-gold-400" />
                </span>
                <Zap className="h-3.5 w-3.5 text-gold-300" aria-hidden="true" />
                Multi-step webhook automation
              </span>
            </motion.div>

            <motion.div variants={fadeUp}>
              <AnimatedHeadline
                text="Turn signed webhooks into reliable automations"
                accentWords={[4, 5]}
                className="text-4xl font-extrabold leading-[1.04] tracking-tight sm:text-5xl lg:text-[3.4rem]"
              />
            </motion.div>

            <motion.p
              variants={fadeUp}
              className="max-w-xl text-base leading-relaxed text-slate-400 sm:text-lg"
            >
              FlowForge receives signed events, runs ordered HTTP workflows on a resilient queue, and
              records every step. Secrets stay redacted, retries are accounted for, and nothing is hidden.
            </motion.p>

            <motion.div variants={fadeUp} className="flex flex-wrap items-center gap-3">
              <Magnetic>
                <Link
                  href="/register"
                  className="group inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-crimson-500 to-primary-500 px-6 py-3.5 text-base font-semibold text-white shadow-glow transition-all hover:brightness-110"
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
                  href="#how"
                  className="group inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-6 py-3.5 text-base font-semibold text-slate-200 backdrop-blur transition-colors hover:border-white/25 hover:bg-white/10"
                >
                  <Play className="h-4 w-4 text-gold-300" aria-hidden="true" />
                  See how it works
                </Link>
              </Magnetic>
            </motion.div>

            <motion.div
              variants={fadeUp}
              className="flex flex-wrap items-center gap-x-6 gap-y-3 text-sm text-slate-400"
            >
              {trust.map((item) => (
                <span key={item} className="flex items-center gap-2">
                  <Check className="h-4 w-4 shrink-0 text-gold-400" aria-hidden="true" />
                  {item}
                </span>
              ))}
            </motion.div>

            <motion.div variants={fadeUp} className="flex items-center gap-2 text-xs text-slate-500">
              <Sparkles className="h-3.5 w-3.5 text-gold-400/70" aria-hidden="true" />
              No credit card required · Set up in minutes
            </motion.div>
          </motion.div>

          <HeroVisual reduce={reduce} />
        </div>
      </div>

      <div aria-hidden="true" className="relative mx-auto w-full max-w-7xl px-5 sm:px-6">
        <div className="h-px w-full bg-gradient-to-r from-transparent via-white/10 to-transparent" />
      </div>
    </section>
  );
}

function HeroVisual({ reduce }: { reduce: boolean | null }) {
  return (
    <motion.div
      initial={reduce ? false : { opacity: 0, y: 30, scale: 0.98 }}
      animate={reduce ? undefined : { opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.8, delay: 0.25, ease: [0.22, 1, 0.36, 1] }}
      className="relative mx-auto w-full max-w-lg lg:max-w-none"
    >
      <div aria-hidden="true" className="absolute -inset-6 rounded-[2rem] bg-gradient-to-br from-crimson-500/25 via-transparent to-gold-400/20 blur-2xl" />

      <div className="absolute inset-0 overflow-hidden rounded-[2rem]">
        <Image
          src="/images/abstract.jpg"
          alt=""
          fill
          sizes="(max-width: 1024px) 100vw, 480px"
          className="object-cover opacity-20 blur-2xl"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/50 to-slate-950/70" />
      </div>

      <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-slate-900/70 shadow-2xl shadow-black/60 backdrop-blur-xl">
        <div className="flex items-center gap-2 border-b border-white/10 px-4 py-3">
          <span className="h-2.5 w-2.5 rounded-full bg-crimson-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-gold-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
          <span className="ml-2 font-mono text-[11px] text-slate-400">flowforge · workflow · order-sync</span>
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-400/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-300">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
            </span>
            live
          </span>
        </div>

        <div className="space-y-3 p-4 sm:p-5">
          <motion.div
            initial={reduce ? false : 'hidden'}
            animate={reduce ? undefined : 'visible'}
            variants={{
              hidden: {},
              visible: { transition: { staggerChildren: 0.16, delayChildren: 0.35 } },
            }}
            className="space-y-3"
          >
            {steps.map((step, index) => (
              <motion.div
                key={step.label}
                variants={{
                  hidden: { opacity: 0, x: -14 },
                  visible: { opacity: 1, x: 0, transition: { duration: 0.5, ease: [0.22, 1, 0.36, 1] } },
                }}
                className="group flex items-start gap-3 rounded-xl border border-white/5 bg-white/[0.03] p-3 transition-colors hover:border-white/15 hover:bg-white/[0.06]"
              >
                <span
                  className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-[11px] font-bold ${
                    step.success
                      ? 'bg-emerald-400/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/30'
                      : 'bg-white/10 text-slate-300'
                  }`}
                >
                  {index + 1}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-mono text-[13px] font-medium text-slate-200">
                      {step.label}
                    </span>
                    {step.success && (
                      <motion.span
                        initial={reduce ? false : { scale: 0 }}
                        animate={reduce ? undefined : { scale: 1 }}
                        transition={{ delay: 0.5 + index * 0.16, type: 'spring', stiffness: 260, damping: 18 }}
                        className="inline-flex"
                      >
                        <Check className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />
                      </motion.span>
                    )}
                  </div>
                  <p className="mt-0.5 truncate font-mono text-[11px] text-slate-500">{step.detail}</p>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>

        <div className="flex items-center gap-2 border-t border-white/10 bg-black/20 px-4 py-2.5 font-mono text-[11px] text-slate-400">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
          execution #8f2a9c · succeeded · 312ms
        </div>
      </div>

      <motion.div
        animate={reduce ? undefined : { y: [0, -10, 0] }}
        transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }}
        className="absolute -left-3 top-14 hidden items-center gap-2.5 rounded-2xl border border-white/15 bg-slate-900/80 px-3.5 py-2.5 shadow-xl backdrop-blur-xl sm:flex"
      >
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-emerald-400/15 text-emerald-300 ring-1 ring-inset ring-emerald-400/25">
          <ShieldCheck className="h-4 w-4" aria-hidden="true" />
        </span>
        <span>
          <span className="block text-xs font-semibold text-slate-100">Signature verified</span>
          <span className="block font-mono text-[10px] text-slate-500">HMAC-SHA256</span>
        </span>
      </motion.div>

      <motion.div
        animate={reduce ? undefined : { y: [0, 12, 0] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut', delay: 0.6 }}
        className="absolute -right-2 top-1/2 hidden -translate-y-1/2 items-center gap-2.5 rounded-2xl border border-white/15 bg-slate-900/80 px-3.5 py-2.5 shadow-xl backdrop-blur-xl sm:flex"
      >
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-gold-400/15 text-gold-300 ring-1 ring-inset ring-gold-400/25">
          <Clock className="h-4 w-4" aria-hidden="true" />
        </span>
        <span>
          <span className="block text-xs font-semibold text-slate-100">184ms</span>
          <span className="block font-mono text-[10px] text-slate-500">step 1 latency</span>
        </span>
      </motion.div>

      <motion.div
        animate={reduce ? undefined : { y: [0, -8, 0] }}
        transition={{ duration: 5.5, repeat: Infinity, ease: 'easeInOut', delay: 1.2 }}
        className="absolute -bottom-5 left-10 hidden items-center gap-2.5 rounded-2xl border border-white/15 bg-slate-900/80 px-3.5 py-2.5 shadow-xl backdrop-blur-xl sm:flex"
      >
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-crimson-400/15 text-crimson-300 ring-1 ring-inset ring-crimson-400/25">
          <Check className="h-4 w-4" aria-hidden="true" />
        </span>
        <span>
          <span className="block text-xs font-semibold text-slate-100">Succeeded</span>
          <span className="block font-mono text-[10px] text-slate-500">3 steps · 0 retries</span>
        </span>
      </motion.div>
    </motion.div>
  );
}
