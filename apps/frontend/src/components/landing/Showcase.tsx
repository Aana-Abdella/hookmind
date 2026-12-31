'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useRef } from 'react';
import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion';
import { ArrowUpRight, Check, Command } from 'lucide-react';

import { Magnetic, Reveal } from './motion';

type RowProps = {
  image: string;
  imageAlt: string;
  imageLabel: string;
  imageMeta: string;
  title: string;
  desc: string;
  points: string[];
  ctaLabel: string;
  ctaHref: string;
  reversed?: boolean;
};

function ShowcaseRow({
  image,
  imageAlt,
  imageLabel,
  imageMeta,
  title,
  desc,
  points,
  ctaLabel,
  ctaHref,
  reversed,
}: RowProps) {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({
    target: ref,
    offset: ['start end', 'end start'],
  });
  const y = useTransform(scrollYProgress, [0, 1], [reduce ? 0 : 46, reduce ? 0 : -46]);
  const scale = useTransform(scrollYProgress, [0, 0.5, 1], [1.06, 1, 1.06]);

  return (
    <div
      ref={ref}
      className={`grid items-center gap-12 lg:grid-cols-2 lg:gap-16 ${reversed ? 'lg:order-2' : ''}`}
    >
      <div className={reversed ? 'lg:order-1' : 'lg:order-2'}>
        <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-slate-900/60 shadow-2xl shadow-black/50">
          <div className="flex items-center gap-2 border-b border-white/10 px-4 py-2.5">
            <span className="h-2 w-2 rounded-full bg-crimson-400/80" />
            <span className="h-2 w-2 rounded-full bg-gold-400/80" />
            <span className="h-2 w-2 rounded-full bg-emerald-400/80" />
            <span className="ml-2 flex items-center gap-1.5 font-mono text-[11px] text-slate-400">
              <Command className="h-3 w-3" aria-hidden="true" />
              {imageLabel}
            </span>
          </div>
          <div className="relative aspect-[16/11] overflow-hidden">
            <motion.div
              style={{ y, scale }}
              className="absolute inset-0"
            >
              <Image
                src={image}
                alt={imageAlt}
                fill
                sizes="(max-width: 1024px) 100vw, 560px)"
                className="object-cover"
              />
            </motion.div>
            <div className="absolute inset-0 bg-gradient-to-t from-slate-950/80 via-transparent to-slate-950/30" />
            <div className="absolute bottom-4 left-4 right-4 flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-slate-950/60 px-3.5 py-2.5 backdrop-blur">
              <span className="font-mono text-[11px] text-slate-300">{imageMeta}</span>
              <span className="inline-flex items-center gap-1.5 rounded-md bg-emerald-400/15 px-2 py-1 font-mono text-[11px] text-emerald-300">
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                succeeded
              </span>
            </div>
          </div>
        </div>
      </div>

      <div className={reversed ? 'lg:order-2' : 'lg:order-1'}>
        <Reveal>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gold-300/80">Showcase</p>
        </Reveal>
        <Reveal delay={0.06}>
          <h2 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">{title}</h2>
        </Reveal>
        <Reveal delay={0.12}>
          <p className="mt-4 max-w-lg text-base leading-relaxed text-slate-400">{desc}</p>
        </Reveal>
        <Reveal delay={0.18}>
          <ul className="mt-6 space-y-3">
            {points.map((point) => (
              <li key={point} className="flex items-start gap-3 text-sm text-slate-300">
                <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-gold-400/15 text-gold-300 ring-1 ring-inset ring-gold-400/25">
                  <Check className="h-3 w-3" aria-hidden="true" />
                </span>
                {point}
              </li>
            ))}
          </ul>
        </Reveal>
        <Reveal delay={0.24}>
          <div className="mt-7">
            <Magnetic strength={0.2}>
              <Link
                href={ctaHref}
                className="group inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-5 py-3 text-sm font-semibold text-slate-200 transition-colors hover:border-white/25 hover:bg-white/10"
              >
                {ctaLabel}
                <ArrowUpRight
                  className="h-4 w-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
                  aria-hidden="true"
                />
              </Link>
            </Magnetic>
          </div>
        </Reveal>
      </div>
    </div>
  );
}

export function Showcase() {
  return (
    <section id="showcase" aria-labelledby="showcase-heading" className="relative mx-auto w-full max-w-7xl px-5 py-20 sm:px-6 lg:py-28">
      <div className="mx-auto max-w-2xl text-center">
        <Reveal>
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gold-300/80">Proven in production</p>
        </Reveal>
        <Reveal delay={0.08}>
          <h2 id="showcase-heading" className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl lg:text-5xl">
            See every step in context
          </h2>
        </Reveal>
        <Reveal delay={0.16}>
          <p className="mt-4 text-base leading-relaxed text-slate-400 lg:text-lg">
            From the first inbound event to the last HTTP call, the full execution is visible,
            searchable, and safe to share.
          </p>
        </Reveal>
      </div>

      <div className="mt-16 space-y-20 lg:mt-24 lg:space-y-28">
        <ShowcaseRow
          image="/images/dashboard.jpg"
          imageAlt="Workflow dashboard with execution metrics"
          imageLabel="dashboard · executions"
          imageMeta="workflow: order-sync · 3 steps"
          title="Watch a run unfold in the dashboard"
          desc="Executions are broken into discrete steps with timings and status. Click any step to inspect the request, response metadata, and any redacted errors."
          points={[
            'Per-step timing and status, color-coded for quick triage',
            'Request and response metadata without storing bodies',
            'Filter and search across every execution and event ID',
          ]}
          ctaLabel="Explore executions"
          ctaHref="/dashboard/executions"
        />

        <ShowcaseRow
          image="/images/code.jpg"
          imageAlt="Code and configuration in an editor"
          imageLabel="workflows · order-sync"
          imageMeta="steps: 3 · retries: 2 · concurrency: 1"
          title="Configure steps with code you can read"
          desc="Define ordered HTTP steps, pass data between them, and attach retries and timeouts. The workflow stays versioned and reviewable."
          points={[
            'Ordered steps with per-step timeouts and retry policy',
            'Pass structured data between steps without glue code',
            'Versioned workflows that team members can review',
          ]}
          ctaLabel="Open the workflow builder"
          ctaHref="/dashboard/workflows"
          reversed
        />
      </div>
    </section>
  );
}
