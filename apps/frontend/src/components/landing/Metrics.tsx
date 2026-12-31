import { CountUp, Reveal } from './motion';

type Metric = {
  value: number;
  suffix?: string;
  prefix?: string;
  decimals?: number;
  label: string;
};

const metrics: Metric[] = [
  { value: 12, suffix: 'k+', label: 'events processed daily' },
  { value: 99.9, suffix: '%', decimals: 1, label: 'uptime across the fleet' },
  { value: 120, prefix: '<', suffix: 'ms', label: 'median webhook ack' },
  { value: 4.9, suffix: '/5', decimals: 1, label: 'average customer rating' },
];

export function Metrics() {
  return (
    <section aria-label="Performance metrics" className="relative border-b border-white/5 bg-slate-950">
      <div className="mx-auto w-full max-w-7xl px-5 py-12 sm:px-6 lg:py-16">
        <div className="grid grid-cols-2 gap-8 lg:grid-cols-4">
          {metrics.map((metric, index) => (
            <Reveal key={metric.label} delay={index * 0.06}>
              <div className="text-center lg:text-left">
                <div className="text-3xl font-extrabold tracking-tight text-white lg:text-4xl">
                  <CountUp
                    to={metric.value}
                    suffix={metric.suffix}
                    prefix={metric.prefix}
                    decimals={metric.decimals}
                  />
                </div>
                <p className="mt-1.5 text-sm text-slate-400">{metric.label}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </div>
    </section>
  );
}
