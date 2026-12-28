'use client';

import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  ArrowDown,
  ArrowLeft,
  Check,
  ChevronDown,
  AlertCircle,
  Clock3,
  Copy,
  GripVertical,
  Play,
  Plus,
  Sparkles,
  Webhook,
  X,
} from 'lucide-react';

import { Spinner } from '@/components/ui/spinner';
import { useToast } from '@/components/ui/toast';
import { workflowAPI } from '@/lib/api';

type WorkflowStep = {
  id: string;
  type: 'ai' | 'http';
  operation?: string;
  config?: Record<string, unknown>;
};

type Workflow = {
  id: string;
  name: string;
  webhookKey: string;
  webhookUrl: string;
  isActive: boolean;
  definition: { trigger?: { type: string }; steps?: WorkflowStep[] };
};

type Execution = {
  id: string;
  status: string;
  createdAt: string;
  inputText?: string;
  outputText?: string;
  errorMessage?: string;
  attempts?: number;
};

type EditorTab = 'editor' | 'executions';

export default function WorkflowDetailsPage() {
  const params = useParams<{ id: string }>();
  const workflowId = params.id;
  const { pushToast } = useToast();
  const [workflow, setWorkflow] = useState<Workflow | null>(null);
  const [executions, setExecutions] = useState<Execution[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<EditorTab>('editor');
  const [stepMenuOpen, setStepMenuOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  const loadWorkflow = useCallback(async () => {
    try {
      const response = await workflowAPI.getById(workflowId);
      setWorkflow(response.data.data as Workflow);
    } catch {
      pushToast('Unable to load this workflow', 'error');
    } finally {
      setLoading(false);
    }
  }, [pushToast, workflowId]);

  const loadExecutions = useCallback(async () => {
    try {
      const response = await workflowAPI.getExecutions(workflowId, { limit: 20, offset: 0 });
      const result = response.data.data;
      setExecutions(Array.isArray(result) ? result : result?.items || []);
    } catch {
      pushToast('Unable to load workflow executions', 'error');
    }
  }, [pushToast, workflowId]);

  useEffect(() => {
    void loadWorkflow();
  }, [loadWorkflow]);

  useEffect(() => {
    if (tab !== 'executions') return;
    void loadExecutions();
    const timer = window.setInterval(() => void loadExecutions(), 5000);
    return () => window.clearInterval(timer);
  }, [loadExecutions, tab]);

  const updateWorkflow = async (changes: Partial<Pick<Workflow, 'name' | 'isActive' | 'definition'>>) => {
    if (!workflow) return;
    setSaving(true);
    try {
      const response = await workflowAPI.update(workflow.id, changes);
      setWorkflow(response.data.data as Workflow);
      pushToast('Workflow saved', 'success');
    } catch {
      pushToast('Unable to save workflow', 'error');
    } finally {
      setSaving(false);
    }
  };

  const addSummarizeStep = () => {
    if (!workflow) return;
    const steps = workflow.definition?.steps || [];
    if (steps.length >= 20) {
      pushToast('A workflow can have up to 20 steps', 'error');
      return;
    }
    const nextStep: WorkflowStep = {
      id: `summarize-${Date.now()}`,
      type: 'ai',
      operation: 'summarize',
      config: {},
    };
    setStepMenuOpen(false);
    void updateWorkflow({
      definition: {
        trigger: workflow.definition?.trigger || { type: 'webhook' },
        steps: [...steps, nextStep],
      },
    });
  };

  const removeStep = (stepId: string) => {
    if (!workflow) return;
    const steps = workflow.definition?.steps || [];
    if (steps.length <= 1) {
      pushToast('A workflow needs at least one action', 'error');
      return;
    }
    void updateWorkflow({
      definition: {
        trigger: workflow.definition?.trigger || { type: 'webhook' },
        steps: steps.filter((step) => step.id !== stepId),
      },
    });
  };

  const copyWebhook = async () => {
    if (!workflow?.webhookUrl) return;
    try {
      await navigator.clipboard.writeText(workflow.webhookUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      pushToast('Could not copy the webhook URL', 'error');
    }
  };

  if (loading) {
    return <div className="flex h-80 items-center justify-center"><Spinner size={32} /></div>;
  }

  if (!workflow) {
    return (
      <div className="mx-auto max-w-lg rounded-xl border border-slate-700 bg-slate-900 p-8 text-center">
        <AlertCircle className="mx-auto text-amber-300" size={28} />
        <h1 className="mt-4 text-xl font-semibold text-slate-100">Workflow unavailable</h1>
        <p className="mt-2 text-sm text-slate-400">It may have been deleted or you may not have access.</p>
        <Link href="/dashboard/workflows" className="btn-secondary mt-5 inline-flex items-center gap-2"><ArrowLeft size={15} /> Back to workflows</Link>
      </div>
    );
  }

  const steps = workflow.definition?.steps || [];

  return (
    <section className="-mx-4 -mt-4 overflow-hidden bg-[#111111] text-zinc-100 md:-mx-6 md:-mt-6">
      <div className="flex min-h-11 items-center gap-2 border-b border-white/10 bg-[#1b1b1b] px-4 text-xs text-zinc-300">
        <Activity size={14} className="text-zinc-400" />
        <span>Workflow editor</span>
        <span className="text-zinc-600">/</span>
        <Link href="/dashboard/workflows" className="hover:text-white">My workflows</Link>
        <span className="text-zinc-600">/</span>
        <span className="truncate text-zinc-100">{workflow.name}</span>
        <span className={`ml-auto rounded-full px-2 py-1 text-[11px] ${workflow.isActive ? 'bg-emerald-400/10 text-emerald-300' : 'bg-zinc-700 text-zinc-300'}`}>
          {workflow.isActive ? 'Active' : 'Disabled'}
        </span>
      </div>

      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 bg-[#171717] px-4 py-3">
        <div className="flex min-w-0 items-center gap-3">
          <Link href="/dashboard/workflows" aria-label="Back to workflows" className="rounded-md p-2 text-zinc-400 hover:bg-white/5 hover:text-white"><ArrowLeft size={17} /></Link>
          <div className="min-w-0">
            <h1 className="truncate text-base font-semibold">{workflow.name}</h1>
            <p className="text-xs text-zinc-500">Webhook automation · {steps.length} {steps.length === 1 ? 'action' : 'actions'}</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={() => void updateWorkflow({ isActive: !workflow.isActive })} disabled={saving} className="rounded-md border border-white/10 px-3 py-2 text-xs text-zinc-300 hover:bg-white/5 disabled:opacity-50">
            {workflow.isActive ? 'Disable' : 'Enable'}
          </button>
          <button onClick={() => void updateWorkflow({ name: workflow.name })} disabled={saving} className="rounded-md border border-white/10 px-3 py-2 text-xs text-zinc-300 hover:bg-white/5 disabled:opacity-50">
            {saving ? 'Saving…' : 'Save'}
          </button>
          <button onClick={() => void loadExecutions()} className="inline-flex items-center gap-2 rounded-md bg-violet-600 px-3 py-2 text-xs font-medium text-white hover:bg-violet-500"><Play size={13} /> Refresh runs</button>
        </div>
      </header>

      <nav className="flex justify-center border-b border-white/10 bg-[#171717] px-3">
        {(['editor', 'executions'] as const).map((item) => (
          <button key={item} onClick={() => setTab(item)} className={`border-b-2 px-4 py-3 text-xs capitalize transition ${tab === item ? 'border-violet-400 text-white' : 'border-transparent text-zinc-500 hover:text-zinc-200'}`}>
            {item === 'editor' ? 'Editor' : 'Executions'}
          </button>
        ))}
      </nav>

      {tab === 'editor' ? (
        <>
          <div className="relative min-h-[480px] overflow-auto bg-[#111111] [background-image:radial-gradient(#303030_0.75px,transparent_0.75px)] [background-size:22px_22px]">
            <div className="absolute right-4 top-4 z-10 flex flex-col gap-1 rounded-full border border-white/10 bg-[#202020] p-1 shadow-xl">
              <button onClick={() => setStepMenuOpen((open) => !open)} aria-label="Add workflow step" className="rounded-full p-2 text-zinc-300 hover:bg-white/10 hover:text-white"><Plus size={17} /></button>
              <button onClick={() => document.getElementById('workflow-canvas')?.scrollIntoView({ behavior: 'smooth', block: 'center' })} aria-label="Center workflow" className="rounded-full p-2 text-zinc-300 hover:bg-white/10 hover:text-white"><Activity size={16} /></button>
            </div>

            {stepMenuOpen && (
              <div className="absolute right-16 top-4 z-20 w-64 rounded-xl border border-white/10 bg-[#202020] p-2 shadow-2xl">
                <p className="px-3 py-2 text-[10px] font-semibold uppercase tracking-[0.16em] text-zinc-500">Available action</p>
                <button onClick={addSummarizeStep} className="flex w-full items-center gap-3 rounded-lg p-3 text-left hover:bg-white/5">
                  <span className="grid h-9 w-9 place-items-center rounded-lg bg-violet-500/15 text-violet-300"><Sparkles size={17} /></span>
                  <span><span className="block text-sm font-medium">AI summarizer</span><span className="block text-xs text-zinc-500">Summarize incoming text</span></span>
                  <Plus size={15} className="ml-auto text-zinc-500" />
                </button>
                <p className="px-3 pb-2 text-[11px] text-zinc-600">Other connectors aren’t available yet.</p>
              </div>
            )}

            <div id="workflow-canvas" className="flex min-w-max items-center justify-center gap-0 px-12 py-20 max-md:justify-start max-md:px-8">
              <article className="w-60 overflow-hidden rounded-xl border border-emerald-400/30 bg-[#202020] shadow-[0_12px_40px_rgba(0,0,0,0.25)]">
                <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3">
                  <span className="grid h-9 w-9 place-items-center rounded-lg bg-emerald-400/10 text-emerald-300"><Webhook size={18} /></span>
                  <div><p className="text-sm font-medium">Webhook trigger</p><p className="text-[11px] text-zinc-500">When a request arrives</p></div>
                  <span className="ml-auto h-2 w-2 rounded-full bg-emerald-400" />
                </div>
                <div className="space-y-2 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Trigger</p>
                  <p className="text-xs text-zinc-300">Receives a text payload</p>
                  <button onClick={() => void copyWebhook()} className="flex w-full items-center justify-center gap-2 rounded-md border border-white/10 px-3 py-2 text-xs text-zinc-300 hover:bg-white/5">
                    {copied ? <Check size={13} /> : <Copy size={13} />}{copied ? 'Webhook URL copied' : 'Copy webhook URL'}
                  </button>
                </div>
              </article>

              {steps.map((step, index) => (
                <div key={step.id} className="flex items-center">
                  <div className="relative flex w-20 items-center justify-center">
                    <div className="h-px w-full border-t border-dashed border-zinc-600" />
                    <span className="absolute grid h-7 w-7 place-items-center rounded-full border border-zinc-600 bg-[#171717] text-zinc-400"><ArrowDown className="rotate-[-90deg]" size={13} /></span>
                  </div>
                  <article className="group w-60 overflow-hidden rounded-xl border border-violet-400/30 bg-[#202020] shadow-[0_12px_40px_rgba(0,0,0,0.25)]">
                    <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3">
                      <span className="grid h-9 w-9 place-items-center rounded-lg bg-violet-400/10 text-violet-300"><Sparkles size={18} /></span>
                      <div><p className="text-sm font-medium">AI summarizer</p><p className="text-[11px] text-zinc-500">Action {index + 1}</p></div>
                      <button onClick={() => removeStep(step.id)} aria-label="Remove action" className="ml-auto rounded p-1 text-zinc-600 opacity-0 hover:bg-white/5 hover:text-red-300 group-hover:opacity-100"><X size={15} /></button>
                    </div>
                    <div className="space-y-2 px-4 py-3">
                      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-zinc-500">Operation</p>
                      <div className="flex items-center justify-between rounded-md border border-white/10 bg-black/10 px-3 py-2 text-xs text-zinc-300">Summarize <ChevronDown size={13} className="text-zinc-600" /></div>
                      <p className="text-[11px] leading-relaxed text-zinc-500">Processes the text from the webhook trigger.</p>
                    </div>
                  </article>
                </div>
              ))}

              <div className="relative flex w-20 items-center justify-center">
                <div className="h-px w-full border-t border-dashed border-zinc-700" />
                <button onClick={() => setStepMenuOpen(true)} aria-label="Add action after workflow" className="absolute grid h-8 w-8 place-items-center rounded-full border border-zinc-600 bg-[#171717] text-zinc-400 hover:border-violet-400 hover:text-violet-300"><Plus size={15} /></button>
              </div>
            </div>
          </div>

          <div className="border-t border-white/10 bg-[#171717]">
            <div className="flex items-center justify-between px-4 py-3">
              <div className="flex items-center gap-2 text-xs font-medium text-zinc-300"><Activity size={14} /> Workflow details</div>
              <button onClick={() => setTab('executions')} className="inline-flex items-center gap-1 text-xs text-zinc-500 hover:text-zinc-200">Open execution history <ChevronDown className="-rotate-90" size={13} /></button>
            </div>
            <div className="grid gap-3 border-t border-white/5 px-4 py-3 md:grid-cols-[1fr_1fr_auto] md:items-center">
              <div className="min-w-0"><p className="mb-1 text-[10px] uppercase tracking-wider text-zinc-600">Webhook endpoint</p><code className="block truncate text-xs text-zinc-400">{workflow.webhookUrl}</code></div>
              <div><p className="mb-1 text-[10px] uppercase tracking-wider text-zinc-600">Request format</p><code className="text-xs text-zinc-400">{`{ "text": "..." }`}</code></div>
              <span className="inline-flex items-center gap-1.5 text-[11px] text-zinc-500"><GripVertical size={13} /> Changes save to this workflow</span>
            </div>
          </div>
        </>
      ) : (
        <div className="min-h-[550px] bg-[#111111] p-4 md:p-6">
          <div className="mx-auto max-w-5xl overflow-hidden rounded-xl border border-white/10 bg-[#191919]">
            <div className="flex items-center justify-between border-b border-white/10 px-4 py-3">
              <div><h2 className="text-sm font-semibold">Execution history</h2><p className="mt-0.5 text-xs text-zinc-500">Refreshes every five seconds while this tab is open.</p></div>
              <button onClick={() => void loadExecutions()} aria-label="Refresh execution history" className="rounded-md border border-white/10 p-2 text-zinc-400 hover:bg-white/5"><Activity size={15} /></button>
            </div>
            {executions.length ? (
              <div className="divide-y divide-white/5">
                {executions.map((execution) => (
                  <div key={execution.id} className="grid gap-3 px-4 py-4 md:grid-cols-[minmax(0,1fr)_130px_180px] md:items-center">
                    <div className="min-w-0"><p className="truncate font-mono text-xs text-zinc-300">{execution.id}</p><p className="mt-1 truncate text-xs text-zinc-500">{execution.errorMessage || execution.outputText || execution.inputText || 'No execution detail available'}</p></div>
                    <span className={`inline-flex w-fit items-center gap-1.5 rounded-full px-2.5 py-1 text-[10px] font-medium ${execution.status === 'SUCCESS' ? 'bg-emerald-400/10 text-emerald-300' : execution.status === 'FAILED' ? 'bg-red-400/10 text-red-300' : 'bg-amber-400/10 text-amber-300'}`}>
                      <span className="h-1.5 w-1.5 rounded-full bg-current" />{execution.status}
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-xs text-zinc-500"><Clock3 size={13} />{new Date(execution.createdAt).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex min-h-72 flex-col items-center justify-center px-5 text-center">
                <span className="grid h-12 w-12 place-items-center rounded-xl border border-white/10 bg-white/[0.03] text-zinc-500"><Activity size={20} /></span>
                <h3 className="mt-4 text-sm font-medium text-zinc-200">No executions yet</h3>
                <p className="mt-1 max-w-sm text-xs leading-5 text-zinc-500">Send a POST request with a `text` field to the webhook endpoint to start a real run.</p>
                <button onClick={() => { setTab('editor'); void copyWebhook(); }} className="mt-4 inline-flex items-center gap-2 rounded-md border border-white/10 px-3 py-2 text-xs text-zinc-300 hover:bg-white/5"><Copy size={13} /> Copy webhook URL</button>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
