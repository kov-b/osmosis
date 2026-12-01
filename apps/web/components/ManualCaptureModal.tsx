"use client";

import type { FormEvent } from "react";
import { useEffect, useState } from "react";
import type {
  DomainSummaryItem,
  LifestyleSlotItem,
  ManualCapturePayload,
  PrimitiveType,
} from "../lib/types";

interface ManualCaptureModalProps {
  readonly open: boolean;
  readonly domains: DomainSummaryItem[];
  readonly slots: LifestyleSlotItem[];
  readonly busy: boolean;
  readonly onClose: () => void;
  readonly onSubmit: (payload: ManualCapturePayload) => Promise<void>;
}

export function ManualCaptureModal({
  open,
  domains,
  slots,
  busy,
  onClose,
  onSubmit,
}: ManualCaptureModalProps) {
  const [title, setTitle] = useState("");
  const [claimSummary, setClaimSummary] = useState("");
  const [anchorCue, setAnchorCue] = useState("");
  const [domainSlug, setDomainSlug] = useState("sleep-circadian");
  const [slotKey, setSlotKey] = useState("upon_waking");
  const [primitiveType, setPrimitiveType] =
    useState<PrimitiveType>("micro_habit");

  useEffect(() => {
    if (!open) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [open, onClose]);

  if (!open) return null;

  const handleFormSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!title.trim() || !claimSummary.trim()) return;
    await onSubmit({
      title: title.trim(),
      claim_summary: claimSummary.trim(),
      anchor_cue: anchorCue.trim() || undefined,
      domain_slug: domainSlug,
      slot_key: slotKey,
      primitive_type: primitiveType,
    });
    setTitle("");
    setClaimSummary("");
    setAnchorCue("");
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: "var(--bg-overlay)" }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="manual-capture-title"
        data-testid="manual-capture-modal"
        className="osm-card w-full max-w-lg rounded-2xl p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="manual-capture-title" className="text-xl font-bold">
              Capture Actionable Insight
            </h2>
            <p className="osm-muted mt-1 text-sm">
              Routes through the Circadian Slot Capacity Governor automatically.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close capture modal"
            className="osm-btn-secondary rounded-lg px-3 py-1.5 text-sm font-medium"
          >
            Close
          </button>
        </div>

        <form onSubmit={handleFormSubmit} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="capture-title-input"
              className="block text-sm font-semibold"
            >
              Protocol Title
            </label>
            <input
              id="capture-title-input"
              data-testid="capture-title-input"
              type="text"
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., 10-Minute Morning Outdoor Sunlight"
              className="osm-input mt-1 w-full rounded-lg px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="capture-summary-input"
              className="block text-sm font-semibold"
            >
              Actionable Claim & Scientific Context
            </label>
            <textarea
              id="capture-summary-input"
              data-testid="capture-summary-input"
              required
              minLength={5}
              rows={3}
              value={claimSummary}
              onChange={(e) => setClaimSummary(e.target.value)}
              placeholder="Step outdoors without sunglasses within 20 minutes of waking..."
              className="osm-input mt-1 w-full rounded-lg px-3 py-2 text-sm"
            />
          </div>

          <div>
            <label
              htmlFor="capture-anchor-input"
              className="block text-sm font-semibold"
            >
              BJ Fogg Tiny Habits Anchor Cue (Optional)
            </label>
            <input
              id="capture-anchor-input"
              data-testid="capture-anchor-input"
              type="text"
              value={anchorCue}
              onChange={(e) => setAnchorCue(e.target.value)}
              placeholder="After my feet touch the floor..."
              className="osm-input mt-1 w-full rounded-lg px-3 py-2 text-sm"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="capture-domain-select"
                className="block text-sm font-semibold"
              >
                Life Domain
              </label>
              <select
                id="capture-domain-select"
                data-testid="capture-domain-select"
                value={domainSlug}
                onChange={(e) => setDomainSlug(e.target.value)}
                className="osm-input mt-1 w-full rounded-lg px-2.5 py-2 text-sm"
              >
                {domains.map((dom) => (
                  <option key={dom.slug} value={dom.slug}>
                    {dom.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="capture-slot-select"
                className="block text-sm font-semibold"
              >
                Circadian Slot
              </label>
              <select
                id="capture-slot-select"
                data-testid="capture-slot-select"
                value={slotKey}
                onChange={(e) => setSlotKey(e.target.value)}
                className="osm-input mt-1 w-full rounded-lg px-2.5 py-2 text-sm"
              >
                {slots.map((slot) => (
                  <option key={slot.slot_key} value={slot.slot_key}>
                    {slot.label} ({slot.active_count}/{slot.max_active_capacity})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="capture-primitive-select"
                className="block text-sm font-semibold"
              >
                Lifecycle Primitive
              </label>
              <select
                id="capture-primitive-select"
                data-testid="capture-primitive-select"
                value={primitiveType}
                onChange={(e) =>
                  setPrimitiveType(e.target.value as PrimitiveType)
                }
                className="osm-input mt-1 w-full rounded-lg px-2.5 py-2 text-sm"
              >
                <option value="micro_habit">Micro-Habit</option>
                <option value="contextual_rule">Contextual Rule</option>
                <option value="experiment">Experiment (14–30d)</option>
                <option value="mental_model">Mental Model</option>
              </select>
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="osm-btn-secondary rounded-lg px-4 py-2 text-sm font-semibold"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              data-testid="capture-submit-btn"
              className="osm-btn-primary rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-60"
            >
              {busy ? "Compiling..." : "Compile Into Routine"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
