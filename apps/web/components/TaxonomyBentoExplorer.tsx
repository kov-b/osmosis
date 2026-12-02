"use client";

import { useState } from "react";
import type { DomainSummaryItem } from "../lib/types";

interface TaxonomyBentoExplorerProps {
  readonly domains: DomainSummaryItem[];
}

function lensBadgeClass(lens: string): string {
  if (lens === "empirical") return "osm-badge-emerald";
  if (lens === "technical") return "osm-badge-indigo";
  return "osm-badge-amber";
}

export function TaxonomyBentoExplorer({ domains }: TaxonomyBentoExplorerProps) {
  const [selectedSlug, setSelectedSlug] = useState<string>(
    domains[0]?.slug ?? "sleep-circadian"
  );

  const selectedDomain =
    domains.find((d) => d.slug === selectedSlug) ?? domains[0];

  return (
    <section
      aria-labelledby="taxonomy-bento-heading"
      data-testid="taxonomy-bento-explorer"
      className="space-y-6"
    >
      <div>
        <h2 id="taxonomy-bento-heading" className="text-xl font-bold">
          Life Taxonomy Bento Explorer (11 Structural Domains)
        </h2>
        <p className="osm-muted mt-1 text-sm">
          Inspect how compiled micro-habits, rules, experiments, and mental
          models distribute across empirical, technical, and traditional
          validation lenses.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {domains.map((domain) => {
          const total = domain.atoms.length;
          const isSelected = selectedDomain?.slug === domain.slug;
          return (
            <button
              key={domain.slug}
              type="button"
              data-testid={`bento-domain-${domain.slug}`}
              aria-pressed={isSelected}
              onClick={() => setSelectedSlug(domain.slug)}
              className={`osm-card flex flex-col justify-between rounded-2xl p-4 text-left transition ${
                isSelected ? "ring-2 ring-emerald-500" : ""
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`${lensBadgeClass(
                      domain.validation_lens
                    )} rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase`}
                  >
                    {domain.validation_lens}
                  </span>
                  <span className="osm-muted font-mono text-xs">
                    {total} {total === 1 ? "atom" : "atoms"}
                  </span>
                </div>
                <h3 className="mt-3 text-base font-bold">{domain.name}</h3>
                <p className="osm-muted mt-1 text-xs leading-relaxed">
                  {domain.description}
                </p>
              </div>

              <div className="osm-muted mt-4 flex flex-wrap gap-3 border-t border-slate-700/40 pt-3 text-xs">
                <span>Active: {domain.active_count}</span>
                <span>Incubator: {domain.incubator_count}</span>
                <span>2nd Nature: {domain.second_nature_count}</span>
                {domain.mental_model_count > 0 && (
                  <span>Models: {domain.mental_model_count}</span>
                )}
              </div>
            </button>
          );
        })}
      </div>

      {selectedDomain && (
        <div
          className="osm-card rounded-2xl p-5"
          data-testid="selected-domain-detail"
        >
          <h3 className="text-lg font-bold">
            {selectedDomain.name} — Compiled Atoms (
            {selectedDomain.atoms.length})
          </h3>
          {selectedDomain.atoms.length === 0 ? (
            <p className="osm-muted mt-2 text-sm">
              No protocols compiled in this domain yet. Use{" "}
              <strong>+ Capture Insight</strong> to add one.
            </p>
          ) : (
            <ul className="mt-3 space-y-3">
              {selectedDomain.atoms.map((atom) => (
                <li key={atom.id} className="osm-subtle rounded-xl p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold">{atom.title}</span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {atom.primitive_type === "mental_model" && (
                        <span
                          data-testid="mental-model-badge"
                          className="osm-badge-emerald rounded-full px-2.5 py-0.5 text-xs font-bold"
                        >
                          Mental Model · Spaced Review
                        </span>
                      )}
                      <span className="osm-badge-indigo rounded-full px-2.5 py-0.5 text-xs font-semibold">
                        {atom.primitive_type} · {atom.status}
                      </span>
                    </div>
                  </div>
                  <p className="osm-muted mt-1 text-xs">{atom.claim_summary}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
