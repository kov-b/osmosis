"use client";

import { useEffect, useState } from "react";
import type { AtomItem, LifestyleSlotItem } from "../lib/types";

interface HabitSwapModalProps {
  readonly incubatorAtom: AtomItem | null;
  readonly targetSlot: LifestyleSlotItem | null;
  readonly busy: boolean;
  readonly onClose: () => void;
  readonly onConfirmSwap: (
    activeAtomId: string,
    incubatorAtomId: string
  ) => Promise<void>;
}

export function HabitSwapModal({
  incubatorAtom,
  targetSlot,
  busy,
  onClose,
  onConfirmSwap,
}: HabitSwapModalProps) {
  const [selectedActiveId, setSelectedActiveId] = useState<string>("");

  useEffect(() => {
    if (targetSlot && targetSlot.active_atoms[0]) {
      setSelectedActiveId(targetSlot.active_atoms[0].id);
    } else {
      setSelectedActiveId("");
    }
  }, [targetSlot]);

  useEffect(() => {
    if (!incubatorAtom) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [incubatorAtom, onClose]);

  if (!incubatorAtom || !targetSlot) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ backgroundColor: "var(--bg-overlay)" }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="habit-swap-dialog-title"
        data-testid="habit-swap-modal"
        className="osm-card w-full max-w-lg rounded-2xl p-6 shadow-2xl"
      >
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="habit-swap-dialog-title" className="text-xl font-bold">
              Cognitive Load Habit Swap
            </h2>
            <p className="osm-muted mt-1 text-sm">
              <strong>{targetSlot.label}</strong> is at capacity (
              {targetSlot.active_count}/{targetSlot.max_active_capacity}). Pause
              one active habit to promote{" "}
              <strong>{incubatorAtom.title}</strong>.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close swap modal"
            className="osm-btn-secondary rounded-lg px-3 py-1.5 text-sm font-medium"
          >
            Close
          </button>
        </div>

        <fieldset className="mt-5 space-y-2">
          <legend className="text-sm font-semibold">
            Select active habit to move to Incubator:
          </legend>
          {targetSlot.active_atoms.map((act) => (
            <label
              key={act.id}
              htmlFor={`swap-radio-${act.id}`}
              className="osm-subtle flex cursor-pointer items-start gap-3 rounded-xl p-3"
            >
              <input
                id={`swap-radio-${act.id}`}
                type="radio"
                name="active-swap-choice"
                value={act.id}
                checked={selectedActiveId === act.id}
                onChange={() => setSelectedActiveId(act.id)}
                className="mt-1"
              />
              <div>
                <span className="block text-sm font-semibold">{act.title}</span>
                <span className="osm-muted block text-xs">
                  Automaticity: {Math.round(act.automaticity_score * 100)}% ·{" "}
                  {act.domain_name}
                </span>
              </div>
            </label>
          ))}
        </fieldset>

        <div className="mt-6 flex justify-end gap-3">
          <button
            type="button"
            onClick={onClose}
            className="osm-btn-secondary rounded-lg px-4 py-2 text-sm font-semibold"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={busy || !selectedActiveId}
            data-testid="confirm-habit-swap-btn"
            onClick={() => onConfirmSwap(selectedActiveId, incubatorAtom.id)}
            className="osm-btn-primary rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-60"
          >
            {busy ? "Swapping..." : "Confirm Atomic Swap"}
          </button>
        </div>
      </div>
    </div>
  );
}
