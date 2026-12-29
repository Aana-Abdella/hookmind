'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { Activity, ArrowRight, Sparkles, Webhook, Workflow as WorkflowIcon } from 'lucide-react';

import { Spinner } from '@/components/ui/spinner';
import { useToast } from '@/components/ui/toast';
import { adminAPI, executionsAPI, workflowAPI } from '@/lib/api';
import { useAuthStore } from '@/store/authStore';

interface RecentExecution {
  id: string;
  workflowName: string;
  status: string;
  createdAt: string;
}

interface WorkflowSummary {
  id: string;
  name: string;
}

interface DashboardStats {
  activeWorkflows: number;
  totalExecutions: number;
  successRate: number;
  failedJobs: number;
  recent: RecentExecution[];
}

export default function DashboardPage() {
  const { pushToast } = useToast();
  const organization = useAuthStore((state) => state.organization);
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === 'ADMIN';
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState<DashboardStats>({
    activeWorkflows: 0,
    totalExecutions: 0,
    successRate: 0,
    failedJobs: 0,
    recent: [],
  });
  const [workflows, setWorkflows] = useState<WorkflowSummary[]>([]);
  const [adminStats, setAdminStats] = useState([
    { label: 'Total users', value: '0' },
    { label: 'Total executions', value: '0' },
    { label: 'Active workflows', value: '0' },
    { label: 'Failed jobs', value: '0' },
    { label: 'System health', value: 'unknown' },
  ]);

  useEffect(() => {
    let interval: ReturnType<typeof setInterval> | undefined;

    const load = async () => {
      try {
        if (isAdmin) {
          const [metricsResponse, healthResponse] = await Promise.all([
            adminAPI.getMetrics(),
            adminAPI.getSystemHealth(),
          ]);
          const metrics = metricsResponse.data.data || {};
          const health = healthResponse.data.data || {};
          setAdminStats([
            { label: 'Total users', value: String(metrics.totalUsers ?? metrics.users ?? 0) },
            { label: 'Total executions', value: String(metrics.totalExecutions ?? metrics.executions?.total ?? 0) },
            { label: 'Active workflows', value: String(metrics.activeWorkflows ?? metrics.workflows ?? 0) },
            { label: 'Failed jobs', value: String(metrics.failedJobs ?? metrics.executions?.failed ?? 0) },
            { label: 'System health', value: String(health.status || health.database?.status || 'unknown') },
          ]);
          return;
        }

        if (!organization?.id) return;
        const organizationId = organization.id;
        const [workflowResponse, statsResponse, logsResponse] = await Promise.all([
          workflowAPI.list(organizationId),
          executionsAPI.getStats(organizationId),
          executionsAPI.list(organizationId, { limit: 5, offset: 0 }),
        ]);
        const workflowRows = Array.isArray(workflowResponse.data.data) ? workflowResponse.data.data : [];
        const executionStats = statsResponse.data.data || {};
        const logPayload = logsResponse.data.data;
        const logRows = Array.isArray(logPayload) ? logPayload : logPayload?.items || [];

        setWorkflows(workflowRows.slice(0, 3).map((item: any) => ({ id: item.id, name: item.name || 'Untitled workflow' })));
        setStats({
          activeWorkflows: workflowRows.filter((item: any) => item.isActive ?? item.isEnabled).length,
          totalExecutions: executionStats.totalExecutions ?? 0,
          successRate: executionStats.successRate ?? 0,
          failedJobs: executionStats.failedCount ?? 0,
          recent: logRows.map((item: any) => ({
            id: item.id,
            workflowName: item.workflowName || item.workflow?.name || 'Workflow',
            status: item.status || 'PENDING',
            createdAt: item.createdAt || item.startedAt || new Date().toISOString(),
          })),
        });
      } catch {
        pushToast(isAdmin ? 'Failed to load admin metrics' : 'Failed to load dashboard metrics', 'error');
      } finally {
        setLoading(false);
      }
    };

    setLoading(true);
    void load();
    if (isAdmin) interval = setInterval(() => void load(), 10000);
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [isAdmin, organization?.id, pushToast]);

  const userKpis = useMemo(() => [
    { label: 'Active workflows', value: stats.activeWorkflows.toString() },
    { label: 'Total executions', value: stats.totalExecutions.toLocaleString() },
    { label: 'Success rate', value: `${stats.successRate}%` },
    { label: 'Failed runs', value: stats.failedJobs.toString() },
  ], [stats]);

  return (
    <main className="-m-4 min-h-[calc(100vh-4rem)] bg-[#f8f7f5] px-5 py-8 text-[#202020] md:-m-6 md:px-10">
      <div className="mx-auto max-w-6xl space-y-5">
        <section className="overflow-hidden rounded-3xl bg-[#fcfbf9] px-5 py-10 text-center [background-image:radial-gradient(#d9d7d2_0.8px,transparent_0.8px)] [background-size:17px_17px] md:px-12 md:py-14">
          <span className="inline-flex items-center gap-2 rounded-full border border-black/10 bg-white/80 px-3 py-1.5 text-xs text-zinc-600">
            <Sparkles size={14} className="text-[#e77f96]" /> {isAdmin ? 'Platform control room' : 'Your automation workspace'}
          </span>
          <h1 className="mx-auto mt-5 max-w-3xl text-4xl font-semibold leading-[1.05] tracking-[-0.045em] text-[#202020] md:text-6xl">
            {isAdmin ? <>See every workflow.<br />Keep every run in view.</> : <>Make your workflows<br />work for you.</>}
          </h1>
          <p className="mx-auto mt-4 max-w-xl text-sm leading-6 text-zinc-600 md:text-base">
            {isAdmin ? 'System-wide visibility for users, automation activity, and service health.' : 'Connect a webhook to AI actions, then follow every run from one clear workspace.'}
          </p>
          <div className="mt-7 flex flex-wrap justify-center gap-2">
            {isAdmin ? <>
              <Link href="/dashboard/admin/platform-metrics" className="inline-flex items-center gap-2 rounded-full bg-[#ffb8c5] px-5 py-3 text-xs font-semibold text-[#302126] transition hover:bg-[#ffa8b8]">Platform metrics <ArrowRight size={14} /></Link>
              <Link href="/dashboard/admin/system-logs" className="rounded-full bg-[#e7e5e2] px-5 py-3 text-xs font-semibold text-zinc-700 transition hover:bg-[#dcdbd7]">System logs</Link>
              <Link href="/dashboard/admin/user-management" className="rounded-full border border-black/10 bg-white/75 px-5 py-3 text-xs font-semibold text-zinc-700 transition hover:bg-white">User management</Link>
            </> : <>
              <Link href="/dashboard/workflows/new" className="inline-flex items-center gap-2 rounded-full bg-[#ffb8c5] px-5 py-3 text-xs font-semibold text-[#302126] transition hover:bg-[#ffa8b8]">Create a workflow <ArrowRight size={14} /></Link>
              <Link href="/dashboard/workflows" className="rounded-full bg-[#e7e5e2] px-5 py-3 text-xs font-semibold text-zinc-700 transition hover:bg-[#dcdbd7]">Browse workflows</Link>
            </>}
          </div>

          {!isAdmin && <div className="mx-auto mt-10 flex max-w-3xl flex-wrap items-center justify-center gap-3 md:gap-5">
            <div className="flex w-48 items-center gap-3 rounded-xl border border-black/[0.07] bg-white px-4 py-3 text-left shadow-sm"><span className="grid h-9 w-9 place-items-center rounded-lg bg-[#f1f0ed] text-zinc-700"><Webhook size={17} /></span><span><span className="block text-xs font-semibold">Webhook</span><span className="block text-[10px] text-zinc-500">Receive an event</span></span></div>
            <span className="hidden h-px w-10 border-t border-dashed border-zinc-400 md:block" />
            <div className="flex w-48 items-center gap-3 rounded-xl border border-black/[0.07] bg-white px-4 py-3 text-left shadow-sm"><span className="grid h-9 w-9 place-items-center rounded-lg bg-[#fff0f3] text-[#df6f86]"><Sparkles size={17} /></span><span><span className="block text-xs font-semibold">AI summarize</span><span className="block text-[10px] text-zinc-500">Process incoming text</span></span></div>
            <span className="hidden h-px w-10 border-t border-dashed border-zinc-400 md:block" />
            <div className="flex w-48 items-center gap-3 rounded-xl border border-black/[0.07] bg-white px-4 py-3 text-left shadow-sm"><span className="grid h-9 w-9 place-items-center rounded-lg bg-[#edf5f0] text-emerald-700"><Activity size={17} /></span><span><span className="block text-xs font-semibold">Execution log</span><span className="block text-[10px] text-zinc-500">Inspect every result</span></span></div>
          </div>}
        </section>

        {loading ? <div className="flex h-40 items-center justify-center"><Spinner size={30} /></div> : isAdmin ? (
          <section className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            {adminStats.map((item) => <article key={item.label} className="rounded-2xl border border-black/[0.06] bg-white p-4 shadow-[0_8px_26px_rgba(30,25,20,0.04)]"><p className="text-[10px] font-medium uppercase tracking-[0.13em] text-zinc-500">{item.label}</p><p className="mt-2 truncate text-xl font-semibold tracking-tight text-[#242321]">{item.value}</p></article>)}
          </section>
        ) : (
          <>
            <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {userKpis.map((item) => <article key={item.label} className="rounded-2xl border border-black/[0.06] bg-white p-4 shadow-[0_8px_26px_rgba(30,25,20,0.04)]"><p className="text-[10px] font-medium uppercase tracking-[0.13em] text-zinc-500">{item.label}</p><p className="mt-2 text-2xl font-semibold tracking-tight text-[#242321]">{item.value}</p></article>)}
            </section>

            <div className="grid gap-5 lg:grid-cols-[0.8fr_1.2fr]">
              <section className="rounded-2xl border border-black/[0.06] bg-white p-5 shadow-[0_8px_26px_rgba(30,25,20,0.04)]">
                <div className="flex items-center justify-between gap-3"><div><h2 className="text-base font-semibold">Your workflows</h2><p className="mt-1 text-xs text-zinc-500">Live from your workspace</p></div><Link href="/dashboard/workflows" className="text-xs font-medium text-zinc-600 hover:text-[#d65e77]">View all</Link></div>
                {workflows.length ? <div className="mt-4 space-y-2">{workflows.map((workflow) => <Link key={workflow.id} href={`/dashboard/workflows/${workflow.id}`} className="flex items-center gap-3 rounded-xl border border-black/[0.06] p-3 transition hover:border-[#f2a5b4] hover:bg-[#fff8f9]"><span className="grid h-9 w-9 place-items-center rounded-lg bg-[#fff0f3] text-[#df6f86]"><WorkflowIcon size={16} /></span><span className="min-w-0 flex-1 truncate text-sm font-medium">{workflow.name}</span><ArrowRight size={14} className="text-zinc-400" /></Link>)}</div> : <div className="mt-5 rounded-xl border border-dashed border-zinc-300 bg-[#faf9f7] px-4 py-6 text-center"><p className="text-sm font-medium">Start with one workflow</p><p className="mt-1 text-xs text-zinc-500">Create a webhook workflow to see it here.</p><Link href="/dashboard/workflows/new" className="mt-4 inline-flex items-center gap-1 text-xs font-semibold text-[#d65e77]">Create workflow <ArrowRight size={13} /></Link></div>}
              </section>

              <section className="overflow-hidden rounded-2xl bg-[#222222] text-white shadow-[0_14px_40px_rgba(20,20,20,0.12)]">
                <div className="flex items-center justify-between border-b border-white/10 px-5 py-4"><div><h2 className="text-sm font-semibold">Recent executions</h2><p className="mt-1 text-xs text-zinc-400">Latest workflow activity</p></div><Link href="/dashboard/executions" className="text-xs text-zinc-300 hover:text-white">View history</Link></div>
                {stats.recent.length ? <div className="divide-y divide-white/[0.08]">{stats.recent.slice(0, 4).map((run) => <div key={run.id} className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 px-5 py-3 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center"><div className="min-w-0"><p className="truncate text-xs font-medium">{run.workflowName}</p><p className="mt-1 font-mono text-[10px] text-zinc-500">{run.id.slice(0, 12)}</p></div><span className={`w-fit rounded-full px-2 py-1 text-[10px] ${run.status === 'SUCCESS' ? 'bg-emerald-300/10 text-emerald-300' : run.status === 'FAILED' ? 'bg-rose-300/10 text-rose-300' : 'bg-amber-200/10 text-amber-200'}`}>{run.status}</span><time className="col-span-2 text-[10px] text-zinc-500 sm:col-span-1">{new Date(run.createdAt).toLocaleString()}</time></div>)}</div> : <div className="px-5 py-9 text-center"><p className="text-sm text-zinc-200">No executions yet</p><p className="mt-1 text-xs text-zinc-500">Run a workflow and its real status will appear here.</p></div>}
              </section>
            </div>
          </>
        )}
      </div>
    </main>
  );
}
