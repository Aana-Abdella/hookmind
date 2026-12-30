'use client';

import Link from 'next/link';
import { motion, useReducedMotion } from 'framer-motion';
import { useEffect, useState } from 'react';
import {
  ArrowRight,
  Check,
  EyeOff,
  Globe2,
  Lock,
  Menu,
  ServerCog,
  ShieldCheck,
  Workflow,
  X,
  Zap,
} from 'lucide-react';

const features = [
  {
    icon: ShieldCheck,
    title: 'Signed webhooks',
    desc: 'Every request is verified with HMAC-SHA256, checked against a timestamp window, and de-duplicated by event ID.',
  },
  {
    icon: Zap,
    title: 'Multi-step workflows',
    desc: 'Chain HTTP steps together, pass data between them, and watch each step finish in order.',
  },
  {
    icon: ServerCog,
    title: 'Built for real traffic',
    desc: 'A Redis queue and Celery workers keep slow endpoints off the request path, with per-workflow rate and body limits.',
  },
  {
    icon: EyeOff,
    title: 'Logs that stay clean',
    desc: 'Step logs record status, duration, and redacted errors. Signing secrets and response bodies never land in your history.',
  },
  {
    icon: Globe2,
    title: 'Any HTTP endpoint',
    desc: 'Send a payload from Stripe, GitHub, Shopify, or your own service. FlowForge only needs a URL and a signed request.',
  },
  {
    icon: Lock,
    title: 'Team-ready access',
    desc: 'Multi-tenant orgs, role-based permissions, and API keys keep every workspace separate.',
  },
];

const securityPoints = [
  'HMAC-SHA256 signatures and a replay-safe timestamp window',
  'Event IDs create stable de-duplication across retries',
  'Signing secrets are encrypted at rest and never logged',
  'Request bodies are capped before parsing',
  'Rejected attempts are logged without raw payloads',
  'Per-workflow rate limits protect endpoints from floods',
];

const stack = [
  { name: 'FastAPI', role: 'Typed API, webhook verification, and workflow validation' },
  { name: 'PostgreSQL', role: 'Workflows, executions, events, and audit-friendly state' },
  { name: 'Redis + Celery', role: 'Durable job queues and isolated execution workers' },
  { name: 'Next.js', role: 'The marketing site and authenticated dashboard' },
];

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

const stagger = {
  hidden: {},
  visible: {
    transition: { staggerChildren: 0.08, delayChildren: 0.05 },
  },
};

export default function HomePage() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const reduce = useReducedMotion();

  useEffect(() => {
    if (!mobileOpen) return;

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false);
    };

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileOpen]);

  const containerVariants = {
    hidden: {},
    visible: {
      transition: { staggerChildren: 0.08, delayChildren: 0.05 },
    },
  };

  const itemVariants = {
    hidden: { opacity: 0, y: reduce ? 0 : 20 },
    visible: {
      opacity: 1,
      y: 0,
      transition: { duration: reduce ? 0 : 0.55, ease: 'easeOut' },
    },
  };

  const animatedProps = reduce
    ? { initial: false as const, whileInView: undefined }
    : { initial: 'hidden' as const, whileInView: 'visible' as const };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-50">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-lg focus:bg-primary-500 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to content
      </a>

      <header className="sticky top-0 z-50 border-b border-slate-800/80 bg-slate-950/85 backdrop-blur-lg">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between gap-4 px-5 py-4 sm:px-6">
          <Link href="/" className="text-xl font-semibold tracking-tight sm:text-2xl">
            Flow<span className="text-primary-400">Forge</span>
          </Link>

          <nav aria-label="Main" className="hidden items-center gap-6 md:flex">
            <Link href="/dashboard" className="text-sm font-medium text-slate-300 transition-colors hover:text-white">
              Product
            </Link>
            <Link href="/documentation" className="text-sm font-medium text-slate-300 transition-colors hover:text-white">
              Docs
            </Link>
            <Link href="/dashboard/webhooks" className="text-sm font-medium text-slate-300 transition-colors hover:text-white">
              Webhooks
            </Link>
          </nav>

          <div className="hidden items-center gap-3 md:flex">
            <Link
              href="/login"
              className="rounded-lg px-4 py-2.5 text-sm font-medium text-slate-300 transition-colors hover:text-white"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-lg bg-primary-500 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-primary-400"
            >
              Start free
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>

          <button
            type="button"
            className="rounded-lg border border-slate-700 p-2 text-slate-300 transition-colors hover:bg-slate-800 md:hidden"
            aria-expanded={mobileOpen}
            aria-controls="mobile-menu"
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
            onClick={() => setMobileOpen((open) => !open)}
          >
            {mobileOpen ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </div>

        {mobileOpen && (
          <nav
            id="mobile-menu"
            aria-label="Mobile"
            className="border-t border-slate-800 bg-slate-950 px-5 py-4 md:hidden"
          >
            <div className="flex flex-col gap-1">
              {[
                ['Product', '/dashboard'],
                ['Webhooks', '/dashboard/webhooks'],
                ['Docs', '/documentation'],
                ['Sign in', '/login'],
                ['Start free', '/register'],
              ].map(([label, href]) => (
                <Link
                  key={String(href)}
                  href={String(href)}
                  className="rounded-lg px-3 py-2.5 text-base font-medium text-slate-300 transition-colors hover:bg-slate-800 hover:text-white"
                  onClick={() => setMobileOpen(false)}
                >
                  {label}
                </Link>
              ))}
            </div>
          </nav>
        )}
      </header>

      <main id="main">
        <section className="relative overflow-hidden">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(99,102,241,0.16),transparent_55%)]"
          />
          <div className="relative mx-auto grid w-full max-w-6xl items-center gap-14 px-5 py-20 sm:px-6 lg:grid-cols-2 lg:py-28">
            <motion.div
              variants={stagger}
              initial={reduce ? false : 'hidden'}
              whileInView={reduce ? undefined : 'visible'}
              viewport={{ once: true, margin: '-80px' }}
              className="space-y-8"
            >
              <motion.p
                variants={itemVariants}
                className="inline-flex items-center gap-2 rounded-full border border-primary-500/30 bg-primary-500/10 px-4 py-1.5 text-xs font-semibold uppercase tracking-wider text-primary-300"
              >
                <Zap className="h-4 w-4" aria-hidden="true" />
                Webhooks + workflows + observability
              </motion.p>

              <motion.h1
                variants={itemVariants}
                className="max-w-2xl text-4xl font-bold leading-tight tracking-tight sm:text-5xl lg:text-6xl"
              >
                Turn signed webhooks into <span className="bg-gradient-to-r from-primary-300 to-primary-500 bg-clip-text text-transparent">reliable automations</span>.
              </motion.h1>

              <motion.p
                variants={itemVariants}
                className="max-w-xl text-lg leading-relaxed text-slate-300"
              >
                FlowForge receives your events, runs multi-step HTTP workflows, and records exactly what happened —
                with secrets kept out of your logs and every retry accounted for.
              </motion.p>

              <motion.div variants={itemVariants} className="flex flex-wrap gap-3">
                <Link
                  href="/register"
                  className="inline-flex items-center gap-2 rounded-lg bg-primary-500 px-6 py-3.5 text-base font-semibold text-white transition-colors hover:bg-primary-400"
                >
                  Start free
                  <ArrowRight className="h-5 w-5" aria-hidden="true" />
                </Link>
                <Link
                  href="/documentation"
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900/60 px-6 py-3.5 text-base font-semibold text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800"
                >
                  Read the docs
                </Link>
              </motion.div>

              <motion.ul
                variants={itemVariants}
                className="flex flex-wrap gap-x-6 gap-y-3 text-sm text-slate-400"
              >
                {['HMAC signatures', 'Event de-duplication', 'Secret-safe logs'].map((item) => (
                  <li key={item} className="flex items-center gap-2">
                    <Check className="h-4 w-4 text-success" aria-hidden="true" />
                    {item}
                  </li>
                ))}
              </motion.ul>
            </motion.div>

            <motion.div
              initial={reduce ? false : { opacity: 0, y: 24 }}
              animate={reduce ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.7, ease: 'easeOut' }}
              className="relative"
            >
              <div className="overflow-hidden rounded-2xl border border-slate-700 bg-slate-900/80 shadow-2xl shadow-black/40">
                <div className="flex items-center gap-2 border-b border-slate-800 px-4 py-3">
                  <span className="h-2.5 w-2.5 rounded-full bg-error/70" aria-hidden="true" />
                  <span className="h-2.5 w-2.5 rounded-full bg-warning/70" aria-hidden="true" />
                  <span className="h-2.5 w-2.5 rounded-full bg-success/70" aria-hidden="true" />
                  <span className="ml-2 font-mono text-xs text-slate-500">flowforge · webhook run</span>
                </div>

                <pre className="overflow-x-auto p-5 font-mono text-[13px] leading-6 text-slate-300">
                  <code>
                    <span className="text-slate-500">$</span> curl -X POST{' '}
                    <span className="text-primary-300">https://api.example.com/api/webhook/ord_123</span>{' '}
                    {'-H'} <span className="text-slate-400">&apos;Content-Type: application/json&apos;</span>{' '}
                    {'-H'} <span className="text-slate-400">&apos;X-Flowforge-Signature: sha256=…&apos;</span>{' '}
                    {'-d'} <span className="text-slate-400">&apos;{"{"}&quot;event&quot;:&quot;order.created&quot;{"}"}&apos;</span>
                    {'\n\n'}
                    <span className="text-success">✓</span> signature verified
                    {'\n'}
                    <span className="text-success">✓</span> event accepted (dedupe key set)
                    {'\n'}
                    <span className="text-primary-300">→</span> queued in Redis
                    {'\n'}
                    <span className="text-success">✓</span> step 1/2 · <span className="text-slate-400">POST /orders</span> · 201 · 184ms
                    {'\n'}
                    <span className="text-success">✓</span> step 2/2 · <span className="text-slate-400">POST /notify</span> · 200 · 92ms
                    {'\n'}
                    <span className="text-slate-500">  logs redacted · output bodies not stored</span>
                  </code>
                </pre>
              </div>

              <div
                aria-hidden="true"
                className="absolute -right-4 -top-6 hidden h-24 w-24 rounded-full bg-primary-500/20 blur-2xl sm:block"
              />
            </motion.div>
          </div>
        </section>

        <section aria-labelledby="platform-heading" className="border-y border-slate-800 bg-slate-900/40">
          <div className="mx-auto w-full max-w-6xl px-5 py-12 sm:px-6">
            <h2 id="platform-heading" className="sr-only">
              Platform guarantees
            </h2>
            <ul className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
              {securityPoints.slice(0, 3).map((point) => (
                <li key={point} className="flex items-start gap-3 text-sm text-slate-300">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
                  {point}
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="features" aria-labelledby="features-heading" className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-6 lg:py-28">
          <motion.div
            variants={stagger}
            initial={reduce ? false : 'hidden'}
            whileInView={reduce ? undefined : 'visible'}
            viewport={{ once: true, margin: '-80px' }}
            className="mx-auto max-w-2xl text-center"
          >
            <motion.p variants={itemVariants} className="text-sm font-semibold uppercase tracking-wider text-primary-400">
              What it does
            </motion.p>
            <motion.h2
              id="features-heading"
              variants={itemVariants}
              className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl lg:text-5xl"
            >
              A dependable pipeline for event-driven work
            </motion.h2>
            <motion.p variants={itemVariants} className="mt-4 text-lg text-slate-400">
              No hidden magic. You define the steps, FlowForge handles delivery, retries at the transport layer, and observability.
            </motion.p>
          </motion.div>

          <motion.div
            variants={stagger}
            initial={reduce ? false : 'hidden'}
            whileInView={reduce ? undefined : 'visible'}
            viewport={{ once: true, margin: '-80px' }}
            className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-3"
          >
            {features.map(({ icon: Icon, title, desc }) => (
              <motion.div
                key={title}
                variants={itemVariants}
                className="group rounded-2xl border border-slate-800 bg-slate-900/50 p-6 transition-colors hover:border-primary-500/40 hover:bg-slate-900"
              >
                <div className="mb-5 flex h-11 w-11 items-center justify-center rounded-xl bg-primary-500/15 text-primary-300 ring-1 ring-inset ring-primary-500/20">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="text-lg font-semibold text-slate-100">{title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{desc}</p>
              </motion.div>
            ))}
          </motion.div>
        </section>

        <section aria-labelledby="automation-heading" className="border-y border-slate-800 bg-slate-900/40">
          <div className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-6 lg:py-28">
            <div className="grid items-center gap-12 lg:grid-cols-2">
              <div>
                <p className="text-sm font-semibold uppercase tracking-wider text-primary-400">Automation</p>
                <h2 id="automation-heading" className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl">
                  Watch an event travel end to end
                </h2>
                <p className="mt-4 text-lg text-slate-400">
                  From the incoming webhook to the last HTTP call, every handoff is observable and every secret stays redacted.
                </p>
              </div>

              <div className="relative overflow-hidden rounded-2xl border border-slate-800 bg-slate-950/80 p-6">
                <svg viewBox="0 0 420 220" className="h-auto w-full" role="img" aria-label="Automation flow diagram">
                  <defs>
                    <linearGradient id="flow" x1="0%" y1="0%" x2="100%" y2="0%">
                      <stop offset="0%" stopColor="#A65454" />
                      <stop offset="100%" stopColor="#C47A7A" />
                    </linearGradient>
                  </defs>

                  {[
                    { x: 30, label: 'Webhook' },
                    { x: 150, label: 'Queue' },
                    { x: 270, label: 'Worker' },
                    { x: 390, label: 'HTTP' },
                  ].map((node, index) => (
                    <g key={node.label}>
                      <circle cx={node.x} cy={110} r={26} fill="#111827" stroke="#8B3A3A" strokeWidth={2} />
                      <text x={node.x} y={114} textAnchor="middle" fill="#F3F4F6" fontSize={11} fontWeight={600}>
                        {node.label}
                      </text>
                      {index < 3 && (
                        <line
                          x1={node.x + 26}
                          y1={110}
                          x2={node.x + 94}
                          y2={110}
                          stroke="url(#flow)"
                          strokeWidth={2}
                          strokeDasharray="6 6"
                        />
                      )}
                    </g>
                  ))}

                  <circle cx={56} cy={110} r={5} fill="#C47A7A">
                    <animate attributeName="cx" values="56;176;296;390" dur="3s" repeatCount="indefinite" />
                    <animate attributeName="opacity" values="1;1;1;0" dur="3s" repeatCount="indefinite" />
                  </circle>
                </svg>
              </div>
            </div>
          </div>
        </section>

        <section id="how" aria-labelledby="how-heading" className="border-y border-slate-800 bg-slate-900/40">
          <div className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-6 lg:py-28">
            <div className="grid gap-12 lg:grid-cols-[0.9fr_1.1fr] lg:items-center">
              <div>
                <motion.p
                  initial={reduce ? false : { opacity: 0, y: 16 }}
                  animate={reduce ? undefined : { opacity: 1, y: 0 }}
                  transition={{ duration: reduce ? 0 : 0.5 }}
                  className="text-sm font-semibold uppercase tracking-wider text-primary-400"
                >
                  How it works
                </motion.p>
                <motion.h2
                  id="how-heading"
                  initial={reduce ? false : { opacity: 0, y: 16 }}
                  animate={reduce ? undefined : { opacity: 1, y: 0 }}
                  transition={{ duration: reduce ? 0 : 0.55, delay: reduce ? 0 : 0.08 }}
                  className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl"
                >
                  From event to execution in three steps
                </motion.h2>
                <motion.p
                  initial={reduce ? false : { opacity: 0, y: 16 }}
                  animate={reduce ? undefined : { opacity: 1, y: 0 }}
                  transition={{ duration: reduce ? 0 : 0.55, delay: reduce ? 0 : 0.16 }}
                  className="mt-4 max-w-md text-lg text-slate-400"
                >
                  You keep your own services. FlowForge sits between the event and the work.
                </motion.p>
              </div>

              <ol className="relative space-y-4">
                {steps.map((step, index) => (
                  <li key={step.title} className="flex gap-4">
                    <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full border border-primary-500/40 bg-primary-500/15 text-sm font-semibold text-primary-300">
                      {index + 1}
                    </div>
                    <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-5">
                      <h3 className="font-semibold text-slate-100">{step.title}</h3>
                      <p className="mt-1 text-sm text-slate-400">{step.desc}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>

            <motion.div
              initial={reduce ? false : { opacity: 0, y: 20 }}
              animate={reduce ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.6, delay: reduce ? 0 : 0.1 }}
              className="mt-14 overflow-hidden rounded-2xl border border-slate-800 bg-slate-950/80"
            >
              <div className="border-b border-slate-800 px-5 py-3 font-mono text-xs text-slate-500">
                signed request
              </div>
              <pre className="overflow-x-auto p-5 font-mono text-[13px] leading-6 text-slate-300">
                <code>
                  <span className="text-slate-500">curl</span> <span className="text-primary-300">-X POST</span>{' '}
                  <span className="text-slate-200">https://api.example.com/api/webhook/ord_123</span>
                  {'\n'}
                  {'  '}
                  <span className="text-slate-500">-H</span> <span className="text-slate-400">&apos;Content-Type: application/json&apos;</span>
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
                  <span className="text-slate-400">&apos;{"{"}&quot;event&quot;:&quot;order.created&quot;,&quot;orderId&quot;:&quot;ord_123&quot;{"}"}&apos;</span>
                  {'\n\n'}
                  <span className="text-success">202 Accepted</span>{' '}
                  <span className="text-slate-500">·</span>{' '}
                  <span className="text-slate-400">execution queued</span>
                </code>
              </pre>
            </motion.div>
          </div>
        </section>

        <section aria-labelledby="stack-heading" className="mx-auto w-full max-w-6xl px-5 py-20 sm:px-6 lg:py-28">
          <motion.div
            variants={stagger}
            initial={reduce ? false : 'hidden'}
            whileInView={reduce ? undefined : 'visible'}
            viewport={{ once: true, margin: '-80px' }}
            className="mx-auto max-w-2xl text-center"
          >
            <motion.p variants={itemVariants} className="text-sm font-semibold uppercase tracking-wider text-primary-400">
              Architecture
            </motion.p>
            <motion.h2
              id="stack-heading"
              variants={itemVariants}
              className="mt-3 text-3xl font-bold tracking-tight sm:text-4xl"
            >
              Simple parts, assembled deliberately
            </motion.h2>
            <motion.p variants={itemVariants} className="mt-4 text-lg text-slate-400">
              A small, legible stack that keeps webhooks fast and executions observable.
            </motion.p>
          </motion.div>

          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {stack.map((item) => (
              <div
                key={item.name}
                className="rounded-2xl border border-slate-800 bg-slate-900/50 p-5"
              >
                <h3 className="font-semibold text-slate-100">{item.name}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{item.role}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="border-t border-slate-800 bg-slate-900/40">
          <div className="mx-auto w-full max-w-4xl px-5 py-16 text-center sm:px-6 lg:py-24">
            <motion.h2
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={reduce ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.5 }}
              className="text-3xl font-bold tracking-tight sm:text-4xl"
            >
              Ready for your next webhook?
            </motion.h2>
            <motion.p
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={reduce ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.5, delay: reduce ? 0 : 0.08 }}
              className="mx-auto mt-4 max-w-xl text-lg text-slate-400"
            >
              Create a workflow, attach your endpoint, and send a signed test event.
            </motion.p>
            <motion.div
              initial={reduce ? false : { opacity: 0, y: 16 }}
              animate={reduce ? undefined : { opacity: 1, y: 0 }}
              transition={{ duration: reduce ? 0 : 0.5, delay: reduce ? 0 : 0.16 }}
              className="mt-8 flex flex-wrap justify-center gap-3"
            >
              <Link
                href="/register"
                className="inline-flex items-center gap-2 rounded-lg bg-primary-500 px-6 py-3.5 text-base font-semibold text-white transition-colors hover:bg-primary-400"
              >
                Start free
                <ArrowRight className="h-5 w-5" aria-hidden="true" />
              </Link>
              <Link
                href="/documentation"
                className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900/60 px-6 py-3.5 text-base font-semibold text-slate-200 transition-colors hover:border-slate-600 hover:bg-slate-800"
              >
                Read the docs
              </Link>
            </motion.div>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-800 bg-slate-950">
        <div className="mx-auto w-full max-w-6xl px-5 py-14 sm:px-6">
          <div className="grid gap-10 md:grid-cols-[1.4fr_1fr_1fr]">
            <div>
              <Link href="/" className="text-xl font-semibold tracking-tight">
                Flow<span className="text-primary-400">Forge</span>
              </Link>
              <p className="mt-3 max-w-sm text-sm leading-relaxed text-slate-400">
                Signed webhooks, multi-step workflows, and step-level logs for teams building event-driven products.
              </p>
            </div>

            <nav aria-label="Product">
              <h3 className="text-sm font-semibold text-slate-200">Product</h3>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-400">
                <li>
                  <Link href="/dashboard" className="transition-colors hover:text-white">
                    Dashboard
                  </Link>
                </li>
                <li>
                  <Link href="/dashboard/workflows" className="transition-colors hover:text-white">
                    Workflows
                  </Link>
                </li>
                <li>
                  <Link href="/dashboard/webhooks" className="transition-colors hover:text-white">
                    Webhooks
                  </Link>
                </li>
              </ul>
            </nav>

            <nav aria-label="Resources">
              <h3 className="text-sm font-semibold text-slate-200">Resources</h3>
              <ul className="mt-4 space-y-2.5 text-sm text-slate-400">
                <li>
                  <Link href="/documentation" className="transition-colors hover:text-white">
                    Documentation
                  </Link>
                </li>
                <li>
                  <Link href="/privacy" className="transition-colors hover:text-white">
                    Privacy
                  </Link>
                </li>
                <li>
                  <Link href="/terms" className="transition-colors hover:text-white">
                    Terms
                  </Link>
                </li>
              </ul>
            </nav>
          </div>

          <div className="mt-10 flex flex-col gap-3 border-t border-slate-800 pt-6 text-sm text-slate-500 sm:flex-row sm:items-center sm:justify-between">
            <p>© {new Date().getFullYear()} FlowForge. All rights reserved.</p>
            <p>Built with FastAPI, Redis, and Next.js.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}