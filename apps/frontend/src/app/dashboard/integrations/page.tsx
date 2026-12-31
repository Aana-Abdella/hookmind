'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bot,
  Check,
  Copy,
  ExternalLink,
  Facebook,
  Instagram,
  Linkedin,
  Mail,
  MessageCircle,
  Slack,
  Video,
  X,
} from 'lucide-react';
import Link from 'next/link';
import { useToast } from '@/components/ui/toast';
import { integrationAPI } from '@/services/api';

type Provider = Record<string, unknown>;
type Connection = Record<string, unknown>;

const ICONS: Record<string, React.ElementType> = {
  openai: Bot,
  gmail: Mail,
  facebook: Facebook,
  instagram: Instagram,
  tiktok: Video,
  whatsapp: MessageCircle,
  linkedin: Linkedin,
  x: X,
  slack: Slack,
  discord: MessageCircle,
};

const CATEGORY_LABELS: Record<string, string> = {
  AI: 'AI',
  'Social media': 'Social media',
  Communication: 'Communication',
  Productivity: 'Productivity',
};

export default function IntegrationsPage() {
  const { pushToast } = useToast();
  const [providers, setProviders] = useState<Provider[]>([]);
  const [connections, setConnections] = useState<Connection[]>([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [selected, setSelected] = useState<Provider | null>(null);
  const [apiKey, setApiKey] = useState('');
  const [useDemo, setUseDemo] = useState(false);
  const [saving, setSaving] = useState(false);
  const [oauthUrl, setOauthUrl] = useState('');

  const connectionByProvider = useMemo(() => {
    const map: Record<string, Connection> = {};
    for (const connection of connections) {
      map[String(connection.providerId)] = connection;
    }
    return map;
  }, [connections]);

  const filteredProviders = useMemo(() => providers, [providers]);

  const loadData = useCallback(async () => {
    try {
      const [catalogResult, connectionsResult] = await Promise.all([
        integrationAPI.catalog(),
        integrationAPI.list(),
      ]);
      setProviders(Array.isArray(catalogResult.data?.providers) ? catalogResult.data.providers : []);
      setConnections(Array.isArray(connectionsResult.data) ? connectionsResult.data : []);
    } catch {
      pushToast('Unable to load integrations', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast]);

  useEffect(() => {
    void loadData();

    const params = new URLSearchParams(window.location.search);
    const status = params.get('status');
    if (status === 'success') {
      pushToast('Integration connected', 'success');
      void loadData();
    } else if (status === 'error') {
      pushToast(params.get('message') || 'Integration connection failed', 'error');
    }
    window.history.replaceState({}, document.title, window.location.pathname);
  }, [loadData, pushToast]);

  const handleOpen = (provider: Provider) => {
    setSelected(provider);
    setApiKey('');
    setUseDemo(false);
    setOauthUrl('');
    setOpen(true);
  };

  const handleConnect = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      const demo = String(selected.authType) === 'apikey' ? !apiKey : useDemo;
      const result = await integrationAPI.connect(String(selected.id), {
        apiKey: apiKey.trim() || undefined,
        demo,
      });
      const data = result.data.data;
      if (data.authorizationUrl) {
        setOauthUrl(String(data.authorizationUrl));
        window.location.href = String(data.authorizationUrl);
        return;
      }
      await loadData();
      setOpen(false);
      pushToast(`${String(selected.name)} connected`, 'success');
    } catch {
      pushToast('Unable to connect integration', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnect = async (connection: Connection) => {
    try {
      await integrationAPI.disconnect(String(connection.id));
      await loadData();
      pushToast('Integration disconnected', 'success');
    } catch {
      pushToast('Unable to disconnect integration', 'error');
    }
  };

  if (loading) {
    return (
      <div className="flex h-96 items-center justify-center"><div className="h-8 w-8 border-2 border-primary-500/30 border-t-primary-500 rounded-full animate-spin" /></div>
    );
  }

  const connectedCount = connections.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-primary-500/30 bg-primary-500/10 px-3 py-1 text-xs font-medium text-primary-300">
            <SettingsIcon /> Integrations
          </div>
          <h1 className="text-2xl font-semibold text-slate-50">Integrations</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">
            Connect your own accounts and use them as workflow triggers and actions.
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm">
          <span className={`rounded-full px-2 py-0.5 text-[10px] ${connectedCount ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-zinc-800/50 text-zinc-500 border border-zinc-700'}`}>
            {connectedCount} connected
          </span>
        </div>
      </div>

      {open && selected ? (
        <div className="fixed inset-0 z-[80] flex items-center justify-center bg-black/70 p-4" onMouseDown={() => setOpen(false)}>
          <section className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-xl border border-slate-700 bg-slate-900 shadow-2xl" onMouseDown={(event) => event.stopPropagation()}>
            <div className="flex items-start justify-between border-b border-slate-700 p-5">
              <div>
                  <div className="flex items-center gap-2 rounded-xl bg-slate-800 p-2 mb-3">
                    {(() => {
                      const Icon = (ICONS[String(selected.id)] || Bot) as React.ElementType;
                      return <Icon size={20} className="text-primary-400" />;
                    })()}
                  </div>
                <h2 className="text-xl font-semibold text-slate-50">Connect {String(selected.name)}</h2>
                <p className="mt-1 text-sm text-slate-400">{String(selected.description)}</p>
              </div>
              <button onClick={() => setOpen(false)} className="rounded-md p-2 text-slate-400 hover:bg-slate-800 hover:text-white">
                <X size={18} />
              </button>
            </div>

            <div className="space-y-5 p-5">
              {String(selected.authType) === 'apikey' ? (
                <>
                  <div>
                    <label className="text-xs font-medium uppercase tracking-wide text-slate-500">API key</label>
                    <input
                      value={apiKey}
                      onChange={(event) => setApiKey(event.target.value)}
                      placeholder="sk-…"
                      className="mt-1 block w-full rounded-md border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-primary-500"
                    />
                    <p className="mt-1 text-xs text-slate-500">Leave blank to use a demo account.</p>
                  </div>
                  <div className="flex gap-3 border-t border-slate-700 pt-5">
                    <button onClick={handleConnect} disabled={saving} className="flex-1 btn-primary disabled:opacity-60">
                      {saving ? 'Connecting…' : 'Connect'}
                    </button>
                    <button onClick={() => setUseDemo(true)} disabled={saving} className="flex-1 btn-secondary disabled:opacity-60">
                      {saving ? 'Connecting…' : 'Use demo account'}
                    </button>
                  </div>
                </>
              ) : (
                <>
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">OAuth permissions</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {(Array.isArray(selected.scopes) ? selected.scopes : []).map((scope: string) => (
                        <span key={scope} className="inline-flex items-center gap-1 rounded-full border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300">
                          <Check size={11} className="text-emerald-400" /> {scope}
                        </span>
                      ))}
                    </div>
                  </div>
                  {String(selected.docsUrl) && (
                    <div className="flex gap-2">
                      <Link href={String(selected.docsUrl)} target="_blank" rel="noreferrer" className="flex-1 inline-flex items-center justify-center gap-2 rounded-md border border-slate-700 bg-slate-900 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800">
                        Provider docs <ExternalLink size={13} />
                      </Link>
                    </div>
                  )}
                  <div className="flex gap-3 border-t border-slate-700 pt-5">
                    <button onClick={() => setUseDemo(true)} disabled={saving} className="flex-1 btn-secondary disabled:opacity-60">
                      {saving ? 'Connecting…' : 'Use demo account'}
                    </button>
                    <button onClick={handleConnect} disabled={saving || !!oauthUrl} className="flex-1 btn-primary disabled:opacity-60">
                      {saving ? 'Connecting…' : oauthUrl ? 'Opening provider…' : 'Continue with OAuth'}
                    </button>
                  </div>
                </>
              )}
            </div>

            <div className="border-t border-slate-700 px-5 pb-4">
              <button onClick={() => setOpen(false)} className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-left text-sm text-slate-300 hover:bg-slate-700">Close</button>
            </div>
          </section>
        </div>
      ) : null}

      <section className="card-surface p-4">
        <div className="flex flex-wrap gap-3">
          <button className="rounded-md px-3 py-2 text-sm border border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-700">All</button>
          {['AI', 'Social media', 'Communication'].map((category) => (
            <button key={category} className="rounded-md px-3 py-2 text-sm border border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-700">
              {category}
            </button>
          ))}
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filteredProviders.length ? (
            filteredProviders.map((provider) => {
              const Icon = (ICONS[String(provider.id)] || Bot) as React.ElementType;
              const connection = connectionByProvider[String(provider.id)];
              const connected = !!connection;
              return (
                <article key={String(provider.id)} className={`card-surface flex min-h-64 flex-col p-5 transition border ${connected ? 'border-emerald-500/30' : 'border-slate-700'}`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className={`flex h-11 w-11 items-center justify-center rounded-xl ${connected ? 'bg-emerald-500/15 text-emerald-400' : 'bg-slate-800 text-slate-400'}`}>
                      <Icon size={22} />
                    </div>
                    <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${connected ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-slate-800 text-slate-500 border border-slate-700'}`}>
                      {connected ? 'Connected' : 'Not connected'}
                    </span>
                  </div>
                  <div className="mt-4 flex-grow">
                    <h2 className="text-lg font-semibold text-slate-50">{String(provider.name)}</h2>
                    <p className="text-xs text-slate-500">by {String(provider.company)}</p>
                    <p className="mt-3 text-sm text-slate-400">{String(provider.description)}</p>
                    {connected && connection.isMock === true && (
                      <p className="mt-2 text-xs text-amber-400">Demo connection — real provider credentials not configured</p>
                    )}
                  </div>
                  <div className="mt-auto pt-5 flex gap-2">
                    {connected ? (
                      <>
                        <button onClick={() => handleDisconnect(connection)} className="flex-1 rounded-md border border-red-500/20 bg-red-500/10 px-3 py-2 text-xs font-medium text-red-400 hover:bg-red-500/20">
                          Disconnect
                        </button>
                        <button className="rounded-md p-2 text-slate-400 hover:bg-slate-800 hover:text-white" title="Copy callback URL">
                          <Copy size={15} />
                        </button>
                      </>
                    ) : (
                      <button onClick={() => handleOpen(provider)} className="flex-1 btn-primary">
                        Connect
                      </button>
                    )}
                  </div>
                </article>
              );
            })
          ) : (
            <div className="card-surface p-10 text-center">
              <h2 className="text-lg font-semibold text-slate-100">No integrations found</h2>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}

function SettingsIcon() {
  return <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"/><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z"/></svg>;
}
