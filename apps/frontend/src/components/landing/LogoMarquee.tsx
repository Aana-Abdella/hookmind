import { Plug, Boxes, GitBranch, Globe2, Cpu, Database } from 'lucide-react';

import { Marquee } from './motion';

const tools = [
  { name: 'Stripe', icon: Plug },
  { name: 'GitHub', icon: GitBranch },
  { name: 'Shopify', icon: Boxes },
  { name: 'Slack', icon: Globe2 },
  { name: 'Notion', icon: Boxes },
  { name: 'Salesforce', icon: Cpu },
  { name: 'Twilio', icon: Database },
  { name: 'Zendesk', icon: Plug },
  { name: 'Linear', icon: GitBranch },
  { name: 'HubSpot', icon: Boxes },
];

export function LogoMarquee() {
  return (
    <section aria-label="Integrations" className="relative border-y border-white/5 bg-slate-900/30">
      <div className="mx-auto w-full max-w-7xl px-5 py-10 sm:px-6">
        <p className="mb-7 text-center text-xs font-semibold uppercase tracking-[0.18em] text-slate-500">
          Sends and receives from the tools you already use
        </p>
        <Marquee
          speed={40}
          items={tools.map(({ name, icon: Icon }) => (
            <span
              key={name}
              className="group inline-flex items-center gap-2.5 text-lg font-semibold tracking-tight text-slate-400 transition-colors hover:text-white"
            >
              <span className="grid h-8 w-8 place-items-center rounded-lg border border-white/10 bg-white/5 text-slate-300 transition-colors group-hover:border-gold-400/30 group-hover:text-gold-300">
                <Icon className="h-4 w-4" aria-hidden="true" />
              </span>
              {name}
            </span>
          ))}
        />
      </div>
    </section>
  );
}
