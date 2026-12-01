"use client";

import type { ChangeEvent, FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import {
  getJobStreamUrl,
  submitJobTriage,
  submitSocialUrl,
  submitUserAssist,
} from "../lib/api";
import type {
  AssistMode,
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
  const [submitting, setSubmitting] = useState(false);
  const [errorText, setErrorText] = useState<string | null>(null);

  const [jobId, setJobId] = useState<string | null>(null);
  const [canonicalUrl, setCanonicalUrl] = useState<string | null>(null);
  const [cacheHit, setCacheHit] = useState<boolean>(false);
  const [observedStages, setObservedStages] = useState<JobStage[]>([]);
  const [currentStage, setCurrentStage] = useState<JobStage | null>(null);
  const [stageMessage, setStageMessage] = useState<string>("");
  const [assistReason, setAssistReason] = useState<string | null>(null);

  // Tier-2 User Assist state
  const [assistMode, setAssistMode] = useState<AssistMode>("caption_paste");
  const [assistText, setAssistText] = useState<string>("");

  // Node 6 HITL Triage editable fields
  const [proposal, setProposal] = useState<StagedAtomProposal | null>(null);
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

  const applyProposalDraft = (prop: StagedAtomProposal) => {
    setProposal(prop);
    setEditTitle(prop.title);
    setEditSummary(prop.claim_summary);
    setEditAnchor(prop.anchor_cue);
    setEditDomain(prop.domain_slug);
    setEditSlot(prop.slot_key);
    setEditPrimitive(prop.primitive_type);
  };

  const connectSse = (targetJobId: string) => {
    eventSourceRef.current?.close();
    const es = new EventSource(getJobStreamUrl(targetJobId));
    eventSourceRef.current = es;

    es.addEventListener("stage", (evt: MessageEvent<string>) => {
      const frame = JSON.parse(evt.data) as SseStageFrame;
      setCurrentStage(frame.stage);
      setStageMessage(frame.message);
      setObservedStages((prev) =>
        prev.includes(frame.stage) ? prev : [...prev, frame.stage]
      );
      if (frame.assist_reason) {
        setAssistReason(frame.assist_reason);
      }
      if (frame.proposal) {
        applyProposalDraft(frame.proposal);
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
    setProposal(null);
    setAssistReason(null);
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
      if (updated.proposal) {
        applyProposalDraft(updated.proposal);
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
      const result = await submitJobTriage(jobId, {
        action,
        title: editTitle.trim(),
        claim_summary: editSummary.trim(),
        anchor_cue: editAnchor.trim(),
        domain_slug: editDomain,
        slot_key: editSlot,
        primitive_type: editPrimitive,
      });
      setCurrentStage(result.job.stage);
      setProposal(null);
      setJobId(null);
      setUrlInput((prev) => (prev === canonicalUrl ? "" : prev));
      if (action === "approve" && result.committed) {
        await onRoutineMutated(result.committed.placement_reason);
      } else {
        await onRoutineMutated("Rejected staged proposal — routine unchanged.");
      }
    } catch (err) {
      setErrorText(err instanceof Error ? err.message : "Triage failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      aria-labelledby="social-intake-heading"
      data-testid="social-link-intake-panel"
      className="osm-card mt-6 rounded-2xl p-5"
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 id="social-intake-heading" className="text-lg font-bold">
            Multimodal Social Link Intake (3-Tier Waterfall + SSE)
          </h2>
          <p className="osm-muted text-xs">
            Paste an Instagram Reel, X/Twitter thread, or YouTube link. Nothing
            mutates your routine without HITL Triage approval.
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
            data-testid="sample-ig-btn"
            onClick={() => {
              const u =
                "https://www.instagram.com/reel/CircadianSun10/?igsh=demo123";
              setUrlInput(u);
              void startUrlCompilation(u);
            }}
            className="osm-btn-secondary rounded-lg px-2.5 py-1 text-xs font-semibold"
          >
            Sample IG Reel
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
        </div>
      </div>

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
      {currentStage === "ready_for_triage" && proposal && (
        <div
          data-testid="hitl-triage-card"
          className="osm-subtle mt-4 space-y-4 rounded-xl p-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="osm-badge-emerald rounded-full px-2.5 py-0.5 text-xs font-bold uppercase">
                HITL Interrupt Gate · Ready for Triage
              </span>
              <h3 className="mt-1 text-base font-bold">
                Review Staged Protocol Proposal
              </h3>
            </div>
            {proposal.hype_flagged && (
              <span
                data-testid="triage-hype-warning"
                className="osm-badge-amber rounded-full px-3 py-1 text-xs font-bold"
              >
                ⚠ Hype Flagged → Downgraded to Incubator Experiment
              </span>
            )}
          </div>

          {proposal.safety_caveat && (
            <p className="osm-badge-amber rounded-lg px-3 py-2 text-xs font-semibold">
              {proposal.safety_caveat}
            </p>
          )}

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
              Approve Into Routine
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
