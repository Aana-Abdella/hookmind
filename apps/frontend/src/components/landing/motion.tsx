'use client';

import {
  animate,
  motion,
  useInView,
  useMotionValue,
  useMotionValueEvent,
  useReducedMotion,
  useSpring,
} from 'framer-motion';
import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';

type RevealProps = {
  children: ReactNode;
  className?: string;
  delay?: number;
  y?: number;
  once?: boolean;
};

export function Reveal({ children, className, delay = 0, y = 28, once = true }: RevealProps) {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y }}
      whileInView={reduce ? undefined : { opacity: 1, y: 0 }}
      viewport={{ once, margin: '-90px' }}
      transition={{ duration: reduce ? 0 : 0.7, delay: reduce ? 0 : delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  );
}

type CountUpProps = {
  to: number;
  suffix?: string;
  prefix?: string;
  duration?: number;
  className?: string;
  decimals?: number;
};

export function CountUp({
  to,
  suffix = '',
  prefix = '',
  duration = 1.7,
  className,
  decimals = 0,
}: CountUpProps) {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, margin: '-20%' });
  const value = useMotionValue(0);
  const [display, setDisplay] = useState('0');

  useMotionValueEvent(value, 'change', (v) =>
    setDisplay(decimals === 0 ? Math.round(v).toLocaleString('en-US') : v.toFixed(decimals)),
  );

  useEffect(() => {
    if (reduce) {
      value.set(to);
      return;
    }
    if (!inView) return;
    const controls = animate(value, to, {
      duration,
      ease: [0.22, 1, 0.36, 1],
      delay: 0.15,
    });
    return () => controls.stop();
  }, [inView, to, duration, reduce, value]);

  return (
    <span ref={ref} className={className}>
      {prefix}
      {display}
      {suffix}
    </span>
  );
}

type TiltCardProps = {
  children: ReactNode;
  className?: string;
  max?: number;
};

export function TiltCard({ children, className, max = 12 }: TiltCardProps) {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLDivElement>(null);
  const rx = useMotionValue(0);
  const ry = useMotionValue(0);
  const srx = useSpring(rx, { stiffness: 180, damping: 22 });
  const sry = useSpring(ry, { stiffness: 180, damping: 22 });

  const onMove = (event: MouseEvent<HTMLDivElement>) => {
    if (reduce) return;
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width - 0.5;
    const py = (event.clientY - rect.top) / rect.height - 0.5;
    ry.set(px * max);
    rx.set(-py * max);
  };

  const onLeave = () => {
    rx.set(0);
    ry.set(0);
  };

  return (
    <div ref={ref} onMouseMove={onMove} onMouseLeave={onLeave} className="h-full" style={{ perspective: 1200 }}>
      <motion.div
        style={{ rotateX: srx, rotateY: sry, transformStyle: 'preserve-3d' }}
        className={`h-full ${className ?? ''}`}
      >
        {children}
      </motion.div>
    </div>
  );
}

type MarqueeProps = {
  items: ReactNode[];
  className?: string;
  speed?: number;
  itemClassName?: string;
};

export function Marquee({ items, className, speed = 34, itemClassName }: MarqueeProps) {
  const reduce = useReducedMotion();

  if (reduce) {
    return (
      <div className={`flex flex-wrap items-center justify-center gap-x-10 gap-y-5 ${className}`}>
        {items}
      </div>
    );
  }

  return (
    <div className={`relative overflow-hidden ${className}`}>
      <div
        aria-hidden
        className="pointer-events-none absolute inset-y-0 left-0 z-10 w-24 bg-gradient-to-r from-slate-950 to-transparent"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 z-10 w-24 bg-gradient-to-l from-slate-950 to-transparent"
      />
      <motion.div
        className="flex w-max will-change-transform"
        animate={{ x: ['0%', '-50%'] }}
        transition={{ duration: speed, ease: 'linear', repeat: Infinity }}
      >
        <div className={`flex shrink-0 items-center gap-12 pr-12 ${itemClassName ?? ''}`}>{items}</div>
        <div aria-hidden className={`flex shrink-0 items-center gap-12 pr-12 ${itemClassName ?? ''}`}>
          {items}
        </div>
      </motion.div>
    </div>
  );
}

type MagneticProps = {
  children: ReactNode;
  className?: string;
  strength?: number;
};

export function Magnetic({ children, className, strength = 0.28 }: MagneticProps) {
  const reduce = useReducedMotion();
  const ref = useRef<HTMLDivElement>(null);
  const x = useMotionValue(0);
  const y = useMotionValue(0);
  const sx = useSpring(x, { stiffness: 220, damping: 16 });
  const sy = useSpring(y, { stiffness: 220, damping: 16 });

  const onMove = (event: MouseEvent<HTMLDivElement>) => {
    if (reduce) return;
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    x.set((event.clientX - (rect.left + rect.width / 2)) * strength);
    y.set((event.clientY - (rect.top + rect.height / 2)) * strength);
  };

  const onLeave = () => {
    x.set(0);
    y.set(0);
  };

  return (
    <div
      ref={ref}
      onMouseMove={onMove}
      onMouseLeave={onLeave}
      className={`inline-block will-change-transform ${className ?? ''}`}
      style={{ perspective: 800 }}
    >
      <motion.div style={{ x: sx, y: sy }}>{children}</motion.div>
    </div>
  );
}

type AnimatedHeadlineProps = {
  text: string;
  accentWords?: number[];
  className?: string;
  accentClassName?: string;
};

export function AnimatedHeadline({
  text,
  accentWords = [],
  className,
  accentClassName = 'text-gradient-warm',
}: AnimatedHeadlineProps) {
  const reduce = useReducedMotion();
  const words = text.split(' ');

  return (
    <h1 className={className}>
      {words.map((word, index) => {
        const isAccent = accentWords.includes(index);
        return (
          <motion.span
            key={`${index}-${word}`}
            initial={reduce ? false : { opacity: 0, y: 26, filter: 'blur(8px)' }}
            animate={reduce ? undefined : { opacity: 1, y: 0, filter: 'blur(0px)' }}
            transition={{
              duration: reduce ? 0 : 0.65,
              delay: 0.12 + index * 0.05,
              ease: [0.22, 1, 0.36, 1],
            }}
            className={`inline-block ${isAccent ? accentClassName : ''}`}
          >
            {word}
            {index < words.length - 1 ? '\u00A0' : ''}
          </motion.span>
        );
      })}
    </h1>
  );
}
