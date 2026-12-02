"use client";

import { useEffect, useState } from "react";
import { fetchRelationshipGraph } from "../lib/api";
import type { GraphExplorerData } from "../lib/types";

export function KnowledgeGraphExplorer() {
  const [graph, setGraph] = useState<GraphExplorerData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    void fetchRelationshipGraph()
      .then((res) => {
        if (active) setGraph(res);
      })
      .catch(() => {
        if (active) setGraph(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return (
      <p className="osm-muted text-sm">
        Loading Neo4j relationship projection...
      </p>
    );
  }

  const nodeLabelById = new Map(
    (graph?.nodes ?? []).map((n) => [n.id, n.label])
  );

  return (
    <section
      aria-labelledby="graph-explorer-heading"
      data-testid="knowledge-graph-explorer"
      className="space-y-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="graph-explorer-heading" className="text-xl font-bold">
            Relationship Graph Explorer (Neo4j AuraDB Sync)
          </h2>
          <p className="osm-muted mt-1 text-xs">
            Inspects ANCHORED_TO circadian bindings, IN_DOMAIN taxonomy edges,
            and historical CONTRADICTS conflict lineages.
          </p>
        </div>

        <div className="flex gap-2">
          <span
            data-testid="graph-anchor-count"
            className="osm-badge-emerald rounded-full px-3 py-1 font-mono text-xs font-bold"
          >
            ANCHORED_TO: {graph?.anchor_edge_count ?? 0}
          </span>
          <span
            data-testid="graph-conflict-count"
            className="osm-badge-amber rounded-full px-3 py-1 font-mono text-xs font-bold"
          >
            CONTRADICTS: {graph?.contradiction_edge_count ?? 0}
          </span>
        </div>
      </div>

      {!graph || graph.edges.length === 0 ? (
        <div className="osm-card rounded-2xl p-6">
          <p className="osm-muted text-sm">
            No relationship edges recorded yet. Compile or capture a protocol to
            populate graph nodes and edges.
          </p>
        </div>
      ) : (
        <ul className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {graph.edges.map((edge) => {
            const srcLabel = nodeLabelById.get(edge.source) ?? edge.source;
            const dstLabel = nodeLabelById.get(edge.target) ?? edge.target;
            const isConflict = edge.relationship === "CONTRADICTS";
            return (
              <li
                key={edge.id}
                data-testid={`graph-edge-${edge.relationship}`}
                className="osm-card rounded-xl p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold">{srcLabel}</span>
                  <span
                    className={`${
                      isConflict ? "osm-badge-amber" : "osm-badge-indigo"
                    } rounded-full px-2.5 py-0.5 font-mono text-xs font-bold`}
                  >
                    {edge.relationship}
                  </span>
                  <span className="text-xs font-bold">{dstLabel}</span>
                </div>
                {edge.note && (
                  <p className="osm-muted mt-2 text-xs">{edge.note}</p>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
