import { getHarnessStatusMeta } from "../lib/config";

export default function HomePage() {
  const status = getHarnessStatusMeta(process.env.NEXT_PUBLIC_API_BASE_URL);

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 px-6 py-16">
      <header className="space-y-2 border-b border-slate-800 pb-6">
        <p className="text-xs font-semibold tracking-widest text-emerald-400 uppercase">
          Osmosis · Act I Pre-Production
        </p>
        <h1 className="text-3xl font-bold tracking-tight text-white">
          Knowledge-to-Lifestyle Compiler Harness
        </h1>
        <p className="text-base text-slate-300">
          Pre-production skeleton active. Feature code remains gated until scoping,
          database RLS foundations, and the frozen golden evaluation dataset are
          locked.
        </p>
      </header>

      <section
        aria-labelledby="harness-invariants-heading"
        className="rounded-xl border border-slate-800 bg-slate-900/70 p-6"
      >
        <h2
          id="harness-invariants-heading"
          className="text-lg font-semibold text-white"
        >
          Active Harness Configuration
        </h2>
        <dl className="mt-4 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-slate-400">Lifecycle Stage</dt>
            <dd className="font-mono text-slate-100">{status.phase}</dd>
          </div>
          <div>
            <dt className="text-slate-400">Primary Model Adapter</dt>
            <dd className="font-mono text-slate-100">{status.primaryModel}</dd>
          </div>
          <div>
            <dt className="text-slate-400">Deterministic CI Mode</dt>
            <dd className="font-mono text-emerald-300">
              MOCK_AI={String(status.defaultMockAi)}
            </dd>
          </div>
          <div>
            <dt className="text-slate-400">FastAPI Gateway Target</dt>
            <dd className="font-mono text-slate-100">{status.apiBaseUrl}</dd>
          </div>
        </dl>
      </section>
    </main>
  );
}
