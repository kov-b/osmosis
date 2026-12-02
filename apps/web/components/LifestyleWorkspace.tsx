"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchDashboard,
  fetchUserDataExport,
  promoteIncubatorAtom,
  submitCheckIn,
  submitHabitSwap,
  submitManualCapture,
  triggerCascadingDelete,
  updateSlotCapacity,
} from "../lib/api";
import type {
  AtomItem,
  DashboardData,
  LifestyleSlotItem,
  ManualCapturePayload,
} from "../lib/types";
import { HabitSwapModal } from "./HabitSwapModal";
import { KnowledgeGraphExplorer } from "./KnowledgeGraphExplorer";
import { ManualCaptureModal } from "./ManualCaptureModal";
import { SocialLinkIntakePanel } from "./SocialLinkIntakePanel";
import { TaxonomyBentoExplorer } from "./TaxonomyBentoExplorer";

export function LifestyleWorkspace() {
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [activeTab, setActiveTab] = useState<"flow" | "taxonomy" | "graph">(
    "flow"
  );
  const [dashboard, setDashboard] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [busy, setBusy] = useState<boolean>(false);
  const [bannerMessage, setBannerMessage] = useState<string | null>(null);
  const [graduationCandidate, setGraduationCandidate] =
    useState<AtomItem | null>(null);
  const [captureOpen, setCaptureOpen] = useState<boolean>(false);
  const [swapCandidate, setSwapCandidate] = useState<AtomItem | null>(null);
  const [deleteModalOpen, setDeleteModalOpen] = useState<boolean>(false);
  const [graphRefreshKey, setGraphRefreshKey] = useState<number>(0);

  const loadDashboard = useCallback(async () => {
    try {
      const data = await fetchDashboard();
      setDashboard(data);
    } catch (err) {
      setBannerMessage(
        err instanceof Error ? err.message : "Failed to load lifestyle engine."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCaptureOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const handleManualCapture = async (payload: ManualCapturePayload) => {
    setBusy(true);
    try {
      const res = await submitManualCapture(payload);
      setBannerMessage(res.placement_reason);
      setCaptureOpen(false);
      await loadDashboard();
    } catch (err) {
      setBannerMessage(err instanceof Error ? err.message : "Capture failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleCheckIn = async (atomId: string, completed: boolean) => {
    setBusy(true);
    try {
      const res = await submitCheckIn(atomId, completed);
      if (res.graduated) {
        setBannerMessage(
          `"${res.atom.title}" reached ${Math.round(
            res.new_automaticity * 100
          )}% automaticity and graduated to Second Nature!`
        );
        setGraduationCandidate(res.promotion_candidate);
      } else {
        setBannerMessage(
          `Updated "${res.atom.title}" automaticity to ${Math.round(
            res.new_automaticity * 100
          )}%.`
        );
      }
      await loadDashboard();
    } catch (err) {
      setBannerMessage(err instanceof Error ? err.message : "Check-in failed.");
    } finally {
      setBusy(false);
    }
  };

  const handlePromote = async (atomId: string) => {
    setBusy(true);
    try {
      const promoted = await promoteIncubatorAtom(atomId);
      setBannerMessage(
        `Promoted "${promoted.title}" from Incubator into ${
          promoted.slot_label ?? "routine"
        }.`
      );
      if (graduationCandidate?.id === atomId) {
        setGraduationCandidate(null);
      }
      await loadDashboard();
    } catch (err) {
      setBannerMessage(
        err instanceof Error ? err.message : "Promotion blocked."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmSwap = async (
    activeAtomId: string,
    incubatorAtomId: string
  ) => {
    setBusy(true);
    try {
      const swapped = await submitHabitSwap(activeAtomId, incubatorAtomId);
      setBannerMessage(
        `Swapped "${swapped.promoted_atom.title}" into active routine and moved "${swapped.demoted_atom.title}" to Incubator.`
      );
      setSwapCandidate(null);
      await loadDashboard();
    } catch (err) {
      setBannerMessage(err instanceof Error ? err.message : "Swap failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleCapacityToggle = async (slot: LifestyleSlotItem) => {
    const nextCap = slot.max_active_capacity === 3 ? 4 : 3;
    setBusy(true);
    try {
      await updateSlotCapacity(slot.slot_key, nextCap);
      await loadDashboard();
    } catch (err) {
      setBannerMessage(
        err instanceof Error ? err.message : "Could not update slot capacity."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleExportData = async () => {
    setBusy(true);
    try {
      const bundle = await fetchUserDataExport();
      if (
        typeof window !== "undefined" &&
        typeof URL.createObjectURL === "function"
      ) {
        const blob = new Blob([JSON.stringify(bundle, null, 2)], {
          type: "application/json",
        });
        const href = URL.createObjectURL(blob);
        try {
          const anchor = document.createElement("a");
          anchor.href = href;
          anchor.download = `osmosis-export-${bundle.user_id}.json`;
          document.body.appendChild(anchor);
          anchor.click();
          document.body.removeChild(anchor);
        } finally {
          URL.revokeObjectURL(href);
        }
      }
      setBannerMessage(
        `Exported portable JSON archive (${bundle.atoms.length} atoms, ${bundle.captures.length} captures).`
      );
    } catch (err) {
      setBannerMessage(
        err instanceof Error ? err.message : "Data export failed."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmCascadeDelete = async () => {
    setBusy(true);
    try {
      const receipt = await triggerCascadingDelete();
      setDeleteModalOpen(false);
      setGraduationCandidate(null);
      setGraphRefreshKey((prev) => prev + 1);
      await loadDashboard();
      setBannerMessage(
        `Cascading delete complete — ${receipt.residual_records_remaining} residual records remaining across DB, Neo4j, R2 & caches.`
      );
    } catch (err) {
      setBannerMessage(
        err instanceof Error ? err.message : "Cascading delete failed."
      );
    } finally {
      setBusy(false);
    }
  };

  const resolveSwapTargetSlot = (
    inc: AtomItem | null
  ): LifestyleSlotItem | null => {
    if (!inc || !dashboard) return null;
    return (
      dashboard.slots.find((s) => s.slot_key === inc.slot_key) ??
      dashboard.slots[0] ??
      null
    );
  };

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      {/* Top Header */}
      <header className="flex flex-col gap-4 border-b border-slate-700/50 pb-6 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-xs font-bold tracking-widest uppercase">
            Osmosis · Knowledge-to-Lifestyle Compiler
          </p>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight sm:text-3xl">
            Circadian Routine & Cognitive Load Governor
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            disabled={busy}
            data-testid="export-data-btn"
            onClick={() => void handleExportData()}
            className="osm-btn-secondary rounded-xl px-3 py-2 text-xs font-semibold sm:text-sm"
          >
            Export My Data (JSON)
          </button>

          <button
            type="button"
            disabled={busy}
            data-testid="open-delete-modal-btn"
            onClick={() => setDeleteModalOpen(true)}
            className="osm-btn-secondary rounded-xl px-3 py-2 text-xs font-semibold sm:text-sm"
          >
            Delete All My Data
          </button>

          <button
            type="button"
            data-testid="theme-toggle-btn"
            aria-label={`Theme: ${theme === "dark" ? "Dark" : "Light"} (switch theme)`}
            onClick={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
            className="osm-btn-secondary rounded-xl px-3.5 py-2 text-sm font-semibold"
          >
            Theme: {theme === "dark" ? "Dark" : "Light"}
          </button>

          <button
            type="button"
            data-testid="open-capture-modal-btn"
            onClick={() => setCaptureOpen(true)}
            className="osm-btn-primary rounded-xl px-4 py-2 text-sm font-semibold"
          >
            + Capture Insight (⌘K)
          </button>
        </div>
      </header>

      {/* Summary KPI Strip */}
      {dashboard && (
        <section
          aria-label="Routine cognitive load metrics"
          className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4"
        >
          <div className="osm-card rounded-xl p-4">
            <p className="osm-muted text-xs font-semibold uppercase">
              Active Habits
            </p>
            <p
              data-testid="stat-active-habits"
              className="mt-1 font-mono text-2xl font-bold"
            >
              {dashboard.stats.total_active_habits}
            </p>
          </div>
          <div className="osm-card rounded-xl p-4">
            <p className="osm-muted text-xs font-semibold uppercase">
              Incubator Queue
            </p>
            <p
              data-testid="stat-incubator-count"
              className="mt-1 font-mono text-2xl font-bold"
            >
              {dashboard.stats.total_incubator_items}
            </p>
          </div>
          <div className="osm-card rounded-xl p-4">
            <p className="osm-muted text-xs font-semibold uppercase">
              Second Nature (≥80%)
            </p>
            <p
              data-testid="stat-second-nature-count"
              className="mt-1 font-mono text-2xl font-bold"
            >
              {dashboard.stats.total_second_nature}
            </p>
          </div>
          <div className="osm-card rounded-xl p-4">
            <p className="osm-muted text-xs font-semibold uppercase">
              Mean Automaticity
            </p>
            <p className="mt-1 font-mono text-2xl font-bold">
              {Math.round(dashboard.stats.mean_active_automaticity * 100)}%
            </p>
          </div>
        </section>
      )}

      {/* Phase 2 Multimodal Social Link Intake + Live SSE Triage */}
      {dashboard && (
        <SocialLinkIntakePanel
          domains={dashboard.domains}
          slots={dashboard.slots}
          onRoutineMutated={async (msg) => {
            setBannerMessage(msg);
            setGraphRefreshKey((prev) => prev + 1);
            await loadDashboard();
          }}
        />
      )}

      {/* Feedback / Overflow / Graduation Banner */}
      {bannerMessage && (
        <div
          role="status"
          aria-live="polite"
          data-testid="status-banner"
          className="osm-subtle mt-5 flex flex-col gap-3 rounded-xl p-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <p className="text-sm font-medium">{bannerMessage}</p>
          <div className="flex items-center gap-2">
            {graduationCandidate && (
              <button
                type="button"
                data-testid="graduation-promote-btn"
                disabled={busy}
                onClick={() => handlePromote(graduationCandidate.id)}
                className="osm-btn-primary rounded-lg px-3.5 py-1.5 text-xs font-bold"
              >
                Promote &ldquo;{graduationCandidate.title}&rdquo; Now
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setBannerMessage(null);
                setGraduationCandidate(null);
              }}
              aria-label="Dismiss status message"
              className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {/* Navigation Tabs */}
      <div
        role="tablist"
        aria-label="Lifestyle Compiler Views"
        className="mt-6 flex gap-2 border-b border-slate-700/50 pb-3"
      >
        <button
          role="tab"
          type="button"
          id="tab-flow"
          aria-selected={activeTab === "flow"}
          aria-controls="panel-flow"
          data-testid="tab-todays-flow"
          onClick={() => setActiveTab("flow")}
          className={`${
            activeTab === "flow" ? "osm-btn-primary" : "osm-btn-secondary"
          } rounded-xl px-4 py-2 text-sm font-semibold`}
        >
          Today&apos;s Flow (8 Circadian Slots)
        </button>
        <button
          role="tab"
          type="button"
          id="tab-taxonomy"
          aria-selected={activeTab === "taxonomy"}
          aria-controls="panel-taxonomy"
          data-testid="tab-taxonomy-bento"
          onClick={() => setActiveTab("taxonomy")}
          className={`${
            activeTab === "taxonomy" ? "osm-btn-primary" : "osm-btn-secondary"
          } rounded-xl px-4 py-2 text-sm font-semibold`}
        >
          Life Taxonomy Bento (11 Domains)
        </button>
        <button
          role="tab"
          type="button"
          id="tab-graph"
          aria-selected={activeTab === "graph"}
          aria-controls="panel-graph"
          data-testid="tab-graph-explorer"
          onClick={() => setActiveTab("graph")}
          className={`${
            activeTab === "graph" ? "osm-btn-primary" : "osm-btn-secondary"
          } rounded-xl px-4 py-2 text-sm font-semibold`}
        >
          Relationship Graph (Neo4j)
        </button>
      </div>

      {loading || !dashboard ? (
        <p className="osm-muted mt-8 text-sm">
          Loading circadian slots and taxonomy...
        </p>
      ) : activeTab === "graph" ? (
        <div
          id="panel-graph"
          role="tabpanel"
          aria-labelledby="tab-graph"
          className="mt-6"
        >
          <KnowledgeGraphExplorer key={graphRefreshKey} />
        </div>
      ) : activeTab === "taxonomy" ? (
        <div
          id="panel-taxonomy"
          role="tabpanel"
          aria-labelledby="tab-taxonomy"
          className="mt-6"
        >
          <TaxonomyBentoExplorer domains={dashboard.domains} />
        </div>
      ) : (
        <div
          id="panel-flow"
          role="tabpanel"
          aria-labelledby="tab-flow"
          className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3"
        >
          {/* Left 2 Columns: 8 Circadian Slots */}
          <section
            aria-labelledby="circadian-timeline-heading"
            className="space-y-4 lg:col-span-2"
          >
            <h2 id="circadian-timeline-heading" className="text-xl font-bold">
              Today&apos;s Circadian Timeline
            </h2>

            {dashboard.slots.map((slot) => {
              const isFull = slot.active_count >= slot.max_active_capacity;
              return (
                <article
                  key={slot.slot_key}
                  data-testid={`slot-card-${slot.slot_key}`}
                  className="osm-card rounded-2xl p-5"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-lg font-bold">{slot.label}</h3>
                        <span className="osm-muted font-mono text-xs">
                          {slot.default_window}
                        </span>
                      </div>
                      <p className="osm-muted text-xs">
                        Zeitgeber: {slot.zeitgeber_cue}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <span
                        data-testid={`slot-capacity-${slot.slot_key}`}
                        className={`${
                          isFull ? "osm-badge-amber" : "osm-badge-emerald"
                        } rounded-full px-3 py-1 font-mono text-xs font-bold`}
                      >
                        {slot.active_count} / {slot.max_active_capacity} Active
                      </span>
                      <button
                        type="button"
                        onClick={() => handleCapacityToggle(slot)}
                        aria-label={`Cap: ${slot.max_active_capacity} (${slot.label} capacity)`}
                        className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
                      >
                        Cap: {slot.max_active_capacity}
                      </button>
                    </div>
                  </div>

                  {/* Active Habit Cards */}
                  {slot.active_atoms.length === 0 ? (
                    <p className="osm-muted mt-3 text-xs">
                      Open cognitive bandwidth in this circadian window.
                    </p>
                  ) : (
                    <ul className="mt-4 space-y-3">
                      {slot.active_atoms.map((atom) => {
                        const pct = Math.round(atom.automaticity_score * 100);
                        return (
                          <li
                            key={atom.id}
                            data-testid={`active-atom-${atom.id}`}
                            className="osm-subtle rounded-xl p-4"
                          >
                            <div className="flex flex-wrap items-start justify-between gap-2">
                              <div>
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="text-sm font-bold">
                                    {atom.title}
                                  </span>
                                  <span className="osm-badge-indigo rounded-full px-2 py-0.5 text-xs font-semibold">
                                    {atom.domain_name}
                                  </span>
                                  {atom.evidence_count > 1 && (
                                    <span
                                      data-testid={`evidence-badge-${atom.id}`}
                                      className="osm-badge-emerald rounded-full px-2.5 py-0.5 font-mono text-xs font-bold"
                                    >
                                      ×{atom.evidence_count} Evidence
                                    </span>
                                  )}
                                </div>
                                <p className="osm-muted mt-1 text-xs">
                                  {atom.claim_summary}
                                </p>
                                {atom.anchor_cue && (
                                  <p className="mt-1 text-xs font-medium">
                                    Anchor: &ldquo;{atom.anchor_cue}&rdquo;
                                  </p>
                                )}
                              </div>

                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  disabled={busy}
                                  data-testid={`complete-btn-${atom.id}`}
                                  aria-label={`Complete ${atom.title}`}
                                  onClick={() => handleCheckIn(atom.id, true)}
                                  className="osm-btn-primary rounded-lg px-3 py-1.5 text-xs font-bold"
                                >
                                  ✓ Complete
                                </button>
                                <button
                                  type="button"
                                  disabled={busy}
                                  data-testid={`miss-btn-${atom.id}`}
                                  aria-label={`Miss ${atom.title}`}
                                  onClick={() => handleCheckIn(atom.id, false)}
                                  className="osm-btn-secondary rounded-lg px-3 py-1.5 text-xs font-semibold"
                                >
                                  – Miss
                                </button>
                              </div>
                            </div>

                            {/* Automaticity Progress Bar */}
                            <div className="mt-3">
                              <div className="flex justify-between text-xs font-semibold">
                                <span>
                                  Automaticity EMA ({pct}% / 80% Second Nature)
                                </span>
                                <span data-testid={`auto-pct-${atom.id}`}>
                                  {pct}%
                                </span>
                              </div>
                              <div
                                className="mt-1 h-2 w-full overflow-hidden rounded-full"
                                style={{
                                  backgroundColor: "var(--progress-track)",
                                }}
                              >
                                <div
                                  className="h-full transition-all"
                                  style={{
                                    width: `${Math.min(100, pct)}%`,
                                    backgroundColor: "var(--progress-fill)",
                                  }}
                                />
                              </div>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}

                  {/* Graduated Second Nature Pills */}
                  {slot.second_nature_atoms.length > 0 && (
                    <div
                      className="mt-4 border-t border-slate-700/40 pt-3"
                      data-testid={`second-nature-list-${slot.slot_key}`}
                    >
                      <p className="osm-muted text-xs font-semibold uppercase">
                        Second Nature (Graduated — Zero Slot Load)
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {slot.second_nature_atoms.map((grad) => (
                          <span
                            key={grad.id}
                            data-testid={`second-nature-pill-${grad.id}`}
                            className="osm-badge-emerald rounded-full px-3 py-1 text-xs font-bold"
                          >
                            ★ {grad.title} (
                            {Math.round(grad.automaticity_score * 100)}%)
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </article>
              );
            })}
          </section>

          {/* Right Column: Incubator Queue */}
          <aside
            aria-labelledby="incubator-queue-heading"
            data-testid="incubator-queue-panel"
            className="space-y-4"
          >
            <div className="osm-card rounded-2xl p-5">
              <h2 id="incubator-queue-heading" className="text-xl font-bold">
                Incubator Queue ({dashboard.incubator_queue.length})
              </h2>
              <p className="osm-muted mt-1 text-xs leading-relaxed">
                Overflow protocols wait here safely without causing habit
                fatigue. Promote when an active habit graduates to Second
                Nature, or perform an atomic Habit Swap.
              </p>

              {dashboard.incubator_queue.length === 0 ? (
                <p className="osm-muted mt-4 text-xs">
                  Queue is empty. Overflowed captures will appear here.
                </p>
              ) : (
                <ul className="mt-4 space-y-3">
                  {dashboard.incubator_queue.map((item) => {
                    const targetSlot = dashboard.slots.find(
                      (s) => s.slot_key === item.slot_key
                    );
                    const slotHasRoom = targetSlot
                      ? targetSlot.active_count < targetSlot.max_active_capacity
                      : true;

                    return (
                      <li
                        key={item.id}
                        data-testid={`incubator-item-${item.id}`}
                        className="osm-subtle rounded-xl p-4"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="text-sm font-bold">{item.title}</span>
                          <span className="osm-badge-amber rounded-full px-2.5 py-0.5 text-xs font-semibold">
                            {item.slot_label ?? "Queued"}
                          </span>
                        </div>
                        <p className="osm-muted mt-1 text-xs">
                          {item.claim_summary}
                        </p>

                        <div className="mt-3 flex flex-wrap gap-2">
                          {slotHasRoom ? (
                            <button
                              type="button"
                              disabled={busy}
                              data-testid={`promote-btn-${item.id}`}
                              onClick={() => handlePromote(item.id)}
                              className="osm-btn-primary rounded-lg px-3 py-1.5 text-xs font-bold"
                            >
                              Promote to Active
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={busy}
                              data-testid={`open-swap-btn-${item.id}`}
                              onClick={() => setSwapCandidate(item)}
                              className="osm-btn-secondary rounded-lg px-3 py-1.5 text-xs font-bold"
                            >
                              Swap Into {item.slot_label ?? "Slot"}
                            </button>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          </aside>
        </div>
      )}

      <ManualCaptureModal
        open={captureOpen}
        domains={dashboard?.domains ?? []}
        slots={dashboard?.slots ?? []}
        busy={busy}
        onClose={() => setCaptureOpen(false)}
        onSubmit={handleManualCapture}
      />

      <HabitSwapModal
        incubatorAtom={swapCandidate}
        targetSlot={resolveSwapTargetSlot(swapCandidate)}
        busy={busy}
        onClose={() => setSwapCandidate(null)}
        onConfirmSwap={handleConfirmSwap}
      />

      {deleteModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
          onClick={() => !busy && setDeleteModalOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="privacy-delete-modal-title"
            data-testid="privacy-delete-modal"
            onClick={(e) => e.stopPropagation()}
            className="osm-card w-full max-w-md space-y-4 rounded-2xl p-6 shadow-2xl"
          >
            <div>
              <span className="osm-badge-amber rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
                GDPR / CCPA Cascading Purge
              </span>
              <h2
                id="privacy-delete-modal-title"
                className="mt-2 text-lg font-extrabold"
              >
                Delete All My Data Permanently?
              </h2>
              <p className="osm-muted mt-1 text-xs leading-relaxed">
                This action atomically purges all raw captures, compiled
                knowledge atoms, pgvector embeddings, circadian action events,
                Neo4j relationship edges, R2 object blobs, and ingestion job
                caches for your user account, leaving 0 residual records.
              </p>
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                disabled={busy}
                data-testid="cancel-cascade-delete-btn"
                onClick={() => setDeleteModalOpen(false)}
                className="osm-btn-secondary rounded-lg px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={busy}
                data-testid="confirm-cascade-delete-btn"
                onClick={() => void handleConfirmCascadeDelete()}
                className="osm-btn-primary rounded-lg px-4 py-2 text-xs font-bold"
              >
                {busy ? "Purging..." : "Confirm Cascading Delete"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
