"use client";

import type { ChangeEvent, FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import {
  getJobStreamUrl,
  submitJobTriage,
  submitManualCapture,
  submitSocialUrl,
  submitTextExcerpt,
  submitUserAssist,
} from "../lib/api";
import type {
  AssistMode,
  ConflictResolution,
  DomainSummaryItem,
  JobStage,
  LifestyleSlotItem,
  PrimitiveType,
  SseStageFrame,
  StagedAtomProposal,
} from "../lib/types";

interface SocialLinkIntakePanelProps {
  readonly domains: DomainSummaryItem[];
  readonly slots: LifestyleSlotItem[];
  readonly onRoutineMutated: (bannerText: string) => Promise<void>;
}

const PIPELINE_STEPS: readonly JobStage[] = [
  "extracting",
  "validating",
  "slotting",
  "ready_for_triage",
];

export function SocialLinkIntakePanel({
  domains,
  slots,
  onRoutineMutated,
}: SocialLinkIntakePanelProps) {
  const [urlInput, setUrlInput] = useState("");
  const [intakeMode, setIntakeMode] = useState<"url" | "excerpt">("url");
  const [excerptInput, setExcerptInput] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [canonicalUrl, setCanonicalUrl] = useState<string | null>(null);
  const [cacheHit, setCacheHit] = useState<boolean>(false);
  const [observedStages, setObservedStages] = useState<JobStage[]>([]);
  const [currentStage, setCurrentStage] = useState<JobStage | null>(null);
  const [stageMessage, setStageMessage] = useState<string>("");
  const [assistReason, setAssistReason] = useState<string | null>(null);
  const [injectionBlocked, setInjectionBlocked] = useState<boolean>(false);

  // Tier-2 User Assist state
  const [assistMode, setAssistMode] = useState<AssistMode>("caption_paste");
  const [assistText, setAssistText] = useState<string>("");

  // Node 6 HITL Triage proposals + Conflict Resolution state
  const [proposals, setProposals] = useState<StagedAtomProposal[]>([]);
  const [conflictResolution, setConflictResolution] =
    useState<ConflictResolution>("replace_existing");

  const [editTitle, setEditTitle] = useState("");
  const [editSummary, setEditSummary] = useState("");
  const [editAnchor, setEditAnchor] = useState("");
  const [editDomain, setEditDomain] = useState("sleep-circadian");
  const [editSlot, setEditSlot] = useState("upon_waking");
  const [editPrimitive, setEditPrimitive] =
    useState<PrimitiveType>("micro_habit");

  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    return () => {
      eventSourceRef.current?.close();
    };
  }, []);

  const applyProposals = (items: StagedAtomProposal[]) => {
    setProposals(items);
    setConflictResolution("replace_existing");
    const first = items[0];
    if (first) {
      setEditTitle(first.title);
      setEditSummary(first.claim_summary);
      setEditAnchor(first.anchor_cue);
      setEditDomain(first.domain_slug);
      setEditSlot(first.slot_key);
      setEditPrimitive(first.primitive_type);
    }
  };

  const connectSse = (targetJobId: string) => {
    eventSourceRef.current?.close();
    const es = new EventSource(getJobStreamUrl(targetJobId));
    eventSourceRef.current = es;

    es.addEventListener("stage", (evt: MessageEvent<string>) => {
      const frame = JSON.parse(evt.data) as SseStageFrame;
      setCurrentStage(frame.stage);
      setStageMessage(frame.message);
      if (frame.injection_blocked) {
        setInjectionBlocked(true);
      }
      setObservedStages((prev) =>
        prev.includes(frame.stage) ? prev : [...prev, frame.stage]
      );
      if (frame.assist_reason) {
        setAssistReason(frame.assist_reason);
      }
      if (frame.proposals && frame.proposals.length > 0) {
        applyProposals(frame.proposals);
      } else if (frame.proposal) {
        applyProposals([frame.proposal]);
      }
      if (
        frame.stage === "needs_user_assist" ||
        frame.stage === "ready_for_triage" ||
        frame.stage === "approved" ||
        frame.stage === "rejected"
      ) {
        es.close();
        setSubmitting(false);
      }
    });

    es.onerror = () => {
      es.close();
      setSubmitting(false);
    };
  };

  const startUrlCompilation = async (targetUrl: string) => {
    if (!targetUrl.trim()) return;
    setErrorText(null);
    setSubmitting(true);
    setProposals([]);
    setAssistReason(null);
    setInjectionBlocked(false);
    setObservedStages([]);
    setCurrentStage("queued");

    try {
      const accepted = await submitSocialUrl(targetUrl.trim());
      setJobId(accepted.job_id);
      setCanonicalUrl(accepted.canonical_url);
      setCacheHit(accepted.cache_hit);
      connectSse(accepted.job_id);
    } catch (err) {
      setSubmitting(false);
      setCurrentStage(null);
      setErrorText(
        err instanceof Error ? err.message : "Could not submit URL."
      );
    }
  };

  const startZeroSignupPairedDemo = async (
    seedAtom: {
      title: string;
      claim_summary: string;
      domain_slug: string;
      slot_key: string;
    },
    targetUrl: string
  ) => {
    setErrorText(null);
    try {
      const alreadyExists = domains.some((dom) =>
        dom.atoms.some(
          (a) =>
            a.status !== "archived" &&
            a.status !== "rejected" &&
            a.title.toLowerCase() === seedAtom.title.toLowerCase()
        )
      );
      if (!alreadyExists) {
        await submitManualCapture({
          ...seedAtom,
          primitive_type: "micro_habit",
        });
        await onRoutineMutated(`Seeded baseline "${seedAtom.title}" for live demo.`);
      }
      setUrlInput(targetUrl);
      await startUrlCompilation(targetUrl);
    } catch (err) {
      setErrorText(
        err instanceof Error ? err.message : "Could not run live demo sequence."
      );
    }
  };

  const startExcerptCompilation = async (rawExcerpt: string) => {
    if (rawExcerpt.trim().length < 10) {
      setErrorText("Please enter at least 10 characters to compile an excerpt.");
      return;
    }
    setErrorText(null);
    setSubmitting(true);
    setProposals([]);
    setAssistReason(null);
    setInjectionBlocked(false);
    setObservedStages([]);
    setCurrentStage("queued");

    try {
      const accepted = await submitTextExcerpt(rawExcerpt.trim());
      setJobId(accepted.job_id);
      setCanonicalUrl(accepted.canonical_url);
      setCacheHit(accepted.cache_hit);
      connectSse(accepted.job_id);
    } catch (err) {
      setSubmitting(false);
      setCurrentStage(null);
      setErrorText(
        err instanceof Error ? err.message : "Could not submit text excerpt."
      );
    }
  };

  const handleExcerptFormSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    await startExcerptCompilation(excerptInput);
  };

  const handleUrlFormSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    await startUrlCompilation(urlInput);
  };

  const handleFileAssistSelect = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setAssistMode("screenshot_ocr");
    if (file.type.startsWith("text/")) {
      const txt = await file.text();
      setAssistText(txt);
    } else {
      setAssistText(
        `[Uploaded Screenshot: ${file.name}] Morning sunlight 10 minutes upon waking without sunglasses.`
      );
    }
  };

  const handleAssistSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!jobId || !assistText.trim()) return;
    setSubmitting(true);
    setErrorText(null);
    try {
      const updated = await submitUserAssist(
        jobId,
        assistText.trim(),
        assistMode
      );
      setCurrentStage(updated.stage);
      setObservedStages((prev) => [
        ...prev,
        "validating",
        "slotting",
        updated.stage,
      ]);
      setAssistReason(null);
      if (updated.proposals && updated.proposals.length > 0) {
        applyProposals(updated.proposals);
      } else if (updated.proposal) {
        applyProposals([updated.proposal]);
      }
      setAssistText("");
    } catch (err) {
      setErrorText(
        err instanceof Error ? err.message : "Failed to process assisted input."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleTriage = async (action: "approve" | "reject") => {
    if (!jobId) return;
    setSubmitting(true);
    setErrorText(null);
    try {
      const isSingle = proposals.length === 1;
      const result = await submitJobTriage(jobId, {
        action,
        conflict_resolution: conflictResolution,
        ...(isSingle
          ? {
              title: editTitle.trim(),
              claim_summary: editSummary.trim(),
              anchor_cue: editAnchor.trim(),
              domain_slug: editDomain,
              slot_key: editSlot,
              primitive_type: editPrimitive,
            }
          : {}),
      });
      setCurrentStage(result.job.stage);
      setProposals([]);
      setJobId(null);
      setUrlInput((prev) => (prev === canonicalUrl ? "" : prev));
      if (action === "approve") {
        const count = result.committed_atoms?.length ?? 0;
        const msg =
          result.committed?.placement_reason ??
          `Compiled ${count} protocol(s) into routine.`;
        await onRoutineMutated(msg);
      } else {
        await onRoutineMutated("Rejected staged proposal — routine unchanged.");
      }
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Triage failed.");
    } finally {
      setSubmitting(false);
    }
  };

  const primaryProposal = proposals[0] ?? null;

  return (
    <section
      aria-labelledby="social-intake-heading"
      data-testid="social-link-intake-panel"
      className="osm-card mt-6 rounded-2xl p-5"
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 id="social-intake-heading" className="text-lg font-bold">
            6-Node LangGraph Compiler & Multimodal Link Intake
          </h2>
          <p className="osm-muted text-xs">
            Splits multi-tip Reels, reinforces duplicates (≥0.86), flags NLI
            conflicts (0.65–0.86), and pauses at Node 6 interrupt().
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            data-testid="sample-x-btn"
            onClick={() => {
              const u = "https://x.com/calnewport/status/188001?s=20&t=track";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Sample X Thread
          </button>
          <button
            type="button"
            data-testid="sample-multitip-btn"
            onClick={() => {
              const u = "https://www.instagram.com/reel/MultiTipMorning3/";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Multi-Tip Reel (3 Atoms)
          </button>
          <button
            type="button"
            data-testid="sample-yt-btn"
            onClick={() => {
              const u = "https://youtu.be/MetabolicWalk10?si=demo456";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Sample YouTube
          </button>
          <button
            type="button"
            data-testid="sample-private-btn"
            onClick={() => {
              const u =
                "https://www.instagram.com/reel/private_locked_reel_99/";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Private Link (Tier-2)
          </button>
          <button
            type="button"
            data-testid="sample-hype-btn"
            onClick={() => {
              const u = "https://www.instagram.com/reel/ClickbaitHypeOregano/";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Clickbait Hype Reel
          </button>
          <button
            type="button"
            data-testid="sample-dedupe-btn"
            onClick={() => {
              void startZeroSignupPairedDemo(
                {
                  title: "500ml Morning Hydration Upon Waking",
                  claim_summary:
                    "Drink 500ml water with a pinch of electrolytes immediately upon waking.",
                  domain_slug: "nutrition-metabolic",
                  slot_key: "upon_waking",
                },
                "https://www.instagram.com/reel/DuplicateHydration/"
              );
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Duplicate Merge (×2)
          </button>
          <button
            type="button"
            data-testid="sample-conflict-btn"
            onClick={() => {
              void startZeroSignupPairedDemo(
                {
                  title: "16:8 Time-Restricted Fasting Until Noon",
                  claim_summary:
                    "Consume zero calories (water or black coffee only) from 20:00 until 12:00 PM upon waking daily.",
                  domain_slug: "nutrition-metabolic",
                  slot_key: "upon_waking",
                },
                "https://www.instagram.com/reel/WakingProtein35g/"
              );
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            16:8 Conflict Demo
          </button>
          <button
            type="button"
            data-testid="sample-book-excerpt-btn"
            onClick={() => {
              const sample =
                "Excerpt (Why We Sleep / Circadian Podcast): To consolidate NREM slow-wave and REM sleep, maintain a consistent wake time within +/- 15 minutes even on weekends, cut all caffeine consumption 10 hours before target bedtime, and keep bedroom ambient light below 1 lux via blackout curtains.";
              setIntakeMode("excerpt");
              setExcerptInput(sample);
              void startExcerptCompilation(sample);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Book Excerpt (3 Atoms)
          </button>
          <button
            type="button"
            data-testid="toggle-excerpt-mode-btn"
            onClick={() =>
              setIntakeMode((m) => (m === "url" ? "excerpt" : "url"))
            }
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            {intakeMode === "url" ? "Book / PDF Paste" : "Social URL Mode"}
          </button>
        </div>
      </div>

      {intakeMode === "url" ? (
        <form
          onSubmit={handleUrlFormSubmit}
          className="mt-4 flex flex-col gap-3 sm:flex-row"
        >
          <div className="flex-1">
            <label htmlFor="social-url-input" className="sr-only">
              Social Media URL to Compile
            </label>
            <input
              id="social-url-input"
              data-testid="social-url-input"
              type="url"
              required
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="https://www.instagram.com/reel/... or https://x.com/.../status/..."
              className="osm-input w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            data-testid="submit-url-btn"
            className="osm-btn-primary rounded-xl px-5 py-2.5 text-sm font-bold disabled:opacity-60"
          >
            {submitting ? "Streaming..." : "Compile Link"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleExcerptFormSubmit} className="mt-4 space-y-2.5">
          <div>
            <label
              htmlFor="excerpt-textarea"
              className="block text-xs font-semibold"
            >
              Book, Podcast, or PDF Excerpt to Atomize
            </label>
            <textarea
              id="excerpt-textarea"
              data-testid="excerpt-textarea"
              required
              minLength={10}
              rows={3}
              value={excerptInput}
              onChange={(e) => setExcerptInput(e.target.value)}
              placeholder="Excerpt (Book / Paper / Podcast): Paste dense multi-protocol notes or PDF highlights here..."
              className="osm-input mt-1 w-full rounded-xl px-3.5 py-2.5 text-sm"
            />
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              data-testid="submit-excerpt-btn"
              className="osm-btn-primary rounded-xl px-5 py-2 text-sm font-bold disabled:opacity-60"
            >
              {submitting ? "Compiling..." : "Compile Excerpt"}
            </button>
          </div>
        </form>
      )}

      {errorText && (
        <p
          role="alert"
          data-testid="intake-error-alert"
          className="osm-badge-amber mt-3 rounded-lg px-3 py-2 text-xs font-semibold"
        >
          {errorText}
        </p>
      )}

      {/* Live SSE Stage Stepper */}
      {currentStage && (
        <div
          data-testid="sse-pipeline-stepper"
          className="osm-subtle mt-4 rounded-xl p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-bold uppercase">
                Live Pipeline:
              </span>
              {PIPELINE_STEPS.map((step) => {
                const reached = observedStages.includes(step);
                return (
                  <span
                    key={step}
                    data-testid={`sse-stage-pill-${step}`}
                    className={`${
                      reached ? "osm-badge-emerald" : "osm-badge-indigo"
                    } rounded-full px-2.5 py-0.5 font-mono text-xs font-semibold`}
                  >
                    {step}
                  </span>
                );
              })}
              {currentStage === "needs_user_assist" && (
                <span
                  data-testid="sse-stage-pill-needs_user_assist"
                  className="osm-badge-amber rounded-full px-2.5 py-0.5 font-mono text-xs font-bold"
                >
                  needs_user_assist
                </span>
              )}
            </div>

            {cacheHit && (
              <span
                data-testid="tier0-cache-hit-badge"
                className="osm-badge-emerald rounded-full px-2.5 py-0.5 font-mono text-xs font-bold"
              >
                Tier-0 SHA256 Cache Hit
              </span>
            )}
          </div>

          {canonicalUrl && (
            <p className="osm-muted mt-2 font-mono text-xs">
              Canonical: {canonicalUrl}
            </p>
          )}
          {stageMessage && (
            <p className="mt-1 text-xs font-medium">{stageMessage}</p>
          )}
          {currentStage === "rejected" && injectionBlocked && (
            <p
              role="alert"
              data-testid="injection-blocked-banner"
              className="osm-badge-amber mt-2 rounded-lg px-3 py-2 text-xs font-bold"
            >
              Prompt Injection Blocked: {stageMessage}
            </p>
          )}
        </div>
      )}

      {/* Tier-2 Graceful User Assist Dropzone */}
      {currentStage === "needs_user_assist" && (
        <form
          onSubmit={handleAssistSubmit}
          data-testid="tier2-assist-dropzone"
          className="osm-subtle mt-4 space-y-3 rounded-xl p-4"
        >
          <div>
            <span className="osm-badge-amber rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
              Tier-2 User Assist Fallback
            </span>
            <h3 className="mt-2 text-sm font-bold">
              Link Requires User Assist — Zero-Crash Recovery
            </h3>
            <p className="osm-muted mt-0.5 text-xs">
              {assistReason ??
                "Paste the post caption, drop a screenshot, or summarize in 10 seconds to continue compilation."}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="assist-mode-select"
                className="block text-xs font-semibold"
              >
                Assist Input Mode
              </label>
              <select
                id="assist-mode-select"
                value={assistMode}
                onChange={(e) => setAssistMode(e.target.value as AssistMode)}
                className="osm-input mt-1 w-full rounded-lg px-2.5 py-1.5 text-xs"
              >
                <option value="caption_paste">Paste Caption / Thread</option>
                <option value="screenshot_ocr">Screenshot OCR Drop</option>
                <option value="voice_note">10-Sec Voice Note Transcript</option>
              </select>
            </div>

            <div>
              <label
                htmlFor="assist-screenshot-file"
                className="block text-xs font-semibold"
              >
                Optional Screenshot / Text File Drop
              </label>
              <input
                id="assist-screenshot-file"
                type="file"
                accept="image/*,.txt"
                onChange={handleFileAssistSelect}
                className="osm-input mt-1 w-full rounded-lg px-2.5 py-1 text-xs"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="tier2-assist-textarea"
              className="block text-xs font-semibold"
            >
              Caption, OCR Text, or Voice Summary
            </label>
            <textarea
              id="tier2-assist-textarea"
              data-testid="tier2-assist-textarea"
              required
              minLength={5}
              rows={3}
              value={assistText}
              onChange={(e) => setAssistText(e.target.value)}
              placeholder="Paste the Reel caption, thread text, or key protocol steps here..."
              className="osm-input mt-1 w-full rounded-lg px-3 py-2 text-xs"
            />
          </div>

          <div className="flex justify-end">
            <button
              type="submit"
              disabled={submitting}
              data-testid="tier2-assist-submit-btn"
              className="osm-btn-primary rounded-lg px-4 py-2 text-xs font-bold"
            >
              Resume Compilation
            </button>
          </div>
        </form>
      )}

      {/* Node 6 Human-in-the-Loop Triage Card */}
      {currentStage === "ready_for_triage" && primaryProposal && (
        <div
          data-testid="hitl-triage-card"
          className="osm-subtle mt-4 space-y-4 rounded-xl p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="osm-badge-emerald rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
                LangGraph Node 6 Interrupt · Ready for Triage
              </span>
              <h3 className="mt-1 text-base font-bold">
                {proposals.length > 1
                  ? `Multi-Atom Split (${proposals.length} Protocols Extracted)`
                  : "Review Staged Protocol Proposal"}
              </h3>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {primaryProposal.evidence_badge && (
                <span
                  data-testid="triage-evidence-badge"
                  className="osm-badge-indigo rounded-full px-3 py-1 font-mono text-xs font-bold"
                >
                  {primaryProposal.evidence_badge}
                </span>
              )}
              {primaryProposal.hype_flagged && (
                <span
                  data-testid="triage-hype-warning"
                  className="osm-badge-amber rounded-full px-3 py-1 text-xs font-bold"
                >
                  ⚠ Hype Flagged → Downgraded to Incubator Experiment
                </span>
              )}
            </div>
          </div>

          {primaryProposal.red_flag_warning && (
            <div
              role="alert"
              data-testid="triage-red-flag-banner"
              className="osm-badge-amber rounded-lg px-3.5 py-2.5 text-xs font-bold"
            >
              {primaryProposal.red_flag_warning}
            </div>
          )}

          {/* Duplicate Merge Reinforcement Banner (Cosine >= 0.86) */}
          {primaryProposal.memory_action === "merge_duplicate" && (
            <div
              data-testid="triage-merge-badge"
              className="osm-card rounded-xl p-3.5"
            >
              <span className="osm-badge-emerald rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
                Merge Reinforcement · Cosine{" "}
                {(primaryProposal.similarity ?? 0.9).toFixed(2)} ≥ 0.86
              </span>
              <p className="mt-1.5 text-xs font-semibold">
                Matches existing protocol:{" "}
                <strong>{primaryProposal.matched_atom_title}</strong>
              </p>
              <p className="osm-muted mt-0.5 text-xs">
                Approving reinforces <code>evidence_count + 1</code> instead of
                creating duplicate checklist clutter.
              </p>
            </div>
          )}

          {/* NLI Contradiction Conflict Card (0.65 <= Cosine < 0.86) */}
          {primaryProposal.memory_action === "conflict_card" && (
            <div
              data-testid="nli-conflict-card"
              className="osm-card space-y-3 rounded-xl p-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="osm-badge-amber rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
                  ⚡ NLI Protocol Conflict Detected (Cosine{" "}
                  {(primaryProposal.similarity ?? 0.72).toFixed(2)})
                </span>
              </div>

              <p className="text-xs font-semibold">
                {primaryProposal.nli_reason}
              </p>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="osm-subtle rounded-lg p-3">
                  <p className="osm-muted text-xs font-bold uppercase">
                    Existing Active Protocol
                  </p>
                  <p className="mt-1 text-xs font-bold">
                    {primaryProposal.matched_atom_title}
                  </p>
                  <p className="osm-muted mt-0.5 text-xs">
                    {primaryProposal.matched_atom_summary}
                  </p>
                </div>
                <div className="osm-subtle rounded-lg p-3">
                  <p className="osm-muted text-xs font-bold uppercase">
                    Incoming Conflicting Claim
                  </p>
                  <p className="mt-1 text-xs font-bold">
                    {primaryProposal.title}
                  </p>
                  <p className="osm-muted mt-0.5 text-xs">
                    {primaryProposal.claim_summary}
                  </p>
                </div>
              </div>

              <fieldset className="space-y-1.5 pt-1">
                <legend className="text-xs font-bold">
                  Choose Conflict Resolution Strategy:
                </legend>
                <label
                  htmlFor="conflict-res-replace"
                  className="flex cursor-pointer items-center gap-2 text-xs font-medium"
                >
                  <input
                    id="conflict-res-replace"
                    data-testid="conflict-res-replace"
                    type="radio"
                    name="conflict-resolution"
                    checked={conflictResolution === "replace_existing"}
                    onChange={() => setConflictResolution("replace_existing")}
                  />
                  Replace Existing Protocol (archive old, activate incoming)
                </label>
                <label
                  htmlFor="conflict-res-experiment"
                  className="flex cursor-pointer items-center gap-2 text-xs font-medium"
                >
                  <input
                    id="conflict-res-experiment"
                    data-testid="conflict-res-experiment"
                    type="radio"
                    name="conflict-resolution"
                    checked={conflictResolution === "run_experiment"}
                    onChange={() => setConflictResolution("run_experiment")}
                  />
                  Stage Incoming as 14-Day Bounded Experiment
                </label>
                <label
                  htmlFor="conflict-res-keep"
                  className="flex cursor-pointer items-center gap-2 text-xs font-medium"
                >
                  <input
                    id="conflict-res-keep"
                    data-testid="conflict-res-keep"
                    type="radio"
                    name="conflict-resolution"
                    checked={conflictResolution === "keep_existing"}
                    onChange={() => setConflictResolution("keep_existing")}
                  />
                  Keep Existing Protocol (discard incoming conflict)
                </label>
              </fieldset>
            </div>
          )}

          {primaryProposal.safety_caveat && (
            <p
              data-testid="triage-safety-caveat"
              className="osm-badge-amber rounded-lg px-3 py-2 text-xs font-semibold"
            >
              {primaryProposal.safety_caveat}
            </p>
          )}

          {primaryProposal.citations && primaryProposal.citations.length > 0 && (
            <div
              data-testid="triage-citations-list"
              className="osm-card rounded-xl p-3"
            >
              <p className="text-xs font-bold uppercase">
                Grounded Evidence Citations ({primaryProposal.validation_lens})
              </p>
              <ul className="mt-1.5 space-y-1">
                {primaryProposal.citations.map((cit) => (
                  <li key={cit.identifier} className="text-xs">
                    <a
                      href={cit.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold underline"
                    >
                      [{cit.identifier}] {cit.title}
                    </a>{" "}
                    <span className="osm-muted">({cit.source})</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {/* Multi-Atom Split List vs Single-Atom Editable Form */}
          {proposals.length > 1 ? (
            <ul className="space-y-2.5" data-testid="multi-atom-proposal-list">
              {proposals.map((prop, index) => (
                <li
                  key={prop.draft_id ?? index}
                  data-testid={`split-proposal-item-${index}`}
                  className="osm-card rounded-xl p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-bold">
                      {index + 1}. {prop.title}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {prop.memory_action === "merge_duplicate" && (
                        <span className="osm-badge-emerald rounded-full px-2 py-0.5 text-xs font-bold">
                          Duplicate Merge
                        </span>
                      )}
                      {prop.memory_action === "conflict_card" && (
                        <span className="osm-badge-amber rounded-full px-2 py-0.5 text-xs font-bold">
                          Conflict: {prop.matched_atom_title}
                        </span>
                      )}
                      <span className="osm-badge-indigo rounded-full px-2.5 py-0.5 font-mono text-xs font-semibold">
                        {prop.domain_slug} → {prop.slot_key}
                      </span>
                    </div>
                  </div>
                  <p className="osm-muted mt-1 text-xs">{prop.claim_summary}</p>
                  {prop.red_flag_warning && (
                    <p className="mt-1.5 text-xs font-semibold text-red-700 dark:text-red-300">
                      {prop.red_flag_warning}
                    </p>
                  )}
                  {prop.safety_caveat && (
                    <p className="osm-muted mt-1 text-xs italic">
                      Safety Note: {prop.safety_caveat}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="triage-title-input"
                    className="block text-xs font-semibold"
                  >
                    Proposed Title
                  </label>
                  <input
                    id="triage-title-input"
                    data-testid="triage-title-input"
                    type="text"
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    className="osm-input mt-1 w-full rounded-lg px-3 py-1.5 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="triage-anchor-input"
                    className="block text-xs font-semibold"
                  >
                    BJ Fogg Anchor Cue
                  </label>
                  <input
                    id="triage-anchor-input"
                    type="text"
                    value={editAnchor}
                    onChange={(e) => setEditAnchor(e.target.value)}
                    className="osm-input mt-1 w-full rounded-lg px-3 py-1.5 text-xs"
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="triage-summary-input"
                  className="block text-xs font-semibold"
                >
                  Compiled Actionable Claim
                </label>
                <textarea
                  id="triage-summary-input"
                  rows={2}
                  value={editSummary}
                  onChange={(e) => setEditSummary(e.target.value)}
                  className="osm-input mt-1 w-full rounded-lg px-3 py-1.5 text-xs"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label
                    htmlFor="triage-domain-select"
                    className="block text-xs font-semibold"
                  >
                    Domain
                  </label>
                  <select
                    id="triage-domain-select"
                    value={editDomain}
                    onChange={(e) => setEditDomain(e.target.value)}
                    className="osm-input mt-1 w-full rounded-lg px-2.5 py-1.5 text-xs"
                  >
                    {domains.map((d) => (
                      <option key={d.slug} value={d.slug}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="triage-slot-select"
                    className="block text-xs font-semibold"
                  >
                    Circadian Slot
                  </label>
                  <select
                    id="triage-slot-select"
                    value={editSlot}
                    onChange={(e) => setEditSlot(e.target.value)}
                    className="osm-input mt-1 w-full rounded-lg px-2.5 py-1.5 text-xs"
                  >
                    {slots.map((s) => (
                      <option key={s.slot_key} value={s.slot_key}>
                        {s.label} ({s.active_count}/{s.max_active_capacity})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label
                    htmlFor="triage-primitive-select"
                    className="block text-xs font-semibold"
                  >
                    Primitive
                  </label>
                  <select
                    id="triage-primitive-select"
                    data-testid="triage-primitive-select"
                    value={editPrimitive}
                    onChange={(e) =>
                      setEditPrimitive(e.target.value as PrimitiveType)
                    }
                    className="osm-input mt-1 w-full rounded-lg px-2.5 py-1.5 text-xs"
                  >
                    <option value="micro_habit">Micro-Habit</option>
                    <option value="contextual_rule">Contextual Rule</option>
                    <option value="experiment">Experiment (14–30d)</option>
                    <option value="mental_model">Mental Model</option>
                  </select>
                </div>
              </div>
            </>
          )}

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              disabled={submitting}
              data-testid="triage-reject-btn"
              onClick={() => handleTriage("reject")}
              className="osm-btn-secondary rounded-lg px-4 py-2 text-xs font-semibold"
            >
              Reject Proposal
            </button>
            <button
              type="button"
              disabled={submitting}
              data-testid="triage-approve-btn"
              onClick={() => handleTriage("approve")}
              className="osm-btn-primary rounded-lg px-4 py-2 text-xs font-bold"
            >
              {proposals.length > 1
                ? `Approve All ${proposals.length} Into Routine`
                : "Approve Into Routine"}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
