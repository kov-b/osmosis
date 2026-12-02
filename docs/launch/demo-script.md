# 90-Second Technical Walkthrough Video Script (`docs/launch/demo-script.md`)

> **Format:** `1920×1080` VP9 `.webm` (`osmosis-demo-walkthrough-1080p.webm` attached to [GitHub Release `v1.0.2`](https://github.com/kov-b/osmosis/releases/tag/v1.0.2)), Dark/Light Split Showcase.  
> **Pre-Recording Setup:** Run `make dev-lite`, open `http://127.0.0.1:3000` alongside terminal showing `evals/deepeval/compiler_eval_results.json` & OTel span output.

---

## Beat-by-Beat Storyboard (`1:30` Total)

### `0:00 – 0:15` · Hook & Cognitive Load Governor (`Today's Flow`)
- **On Screen:** Show `Circadian Routine & Cognitive Load Governor` (`8` biological zeitgeber slots, `Cap: 3` per slot, Forgiving Automaticity EMA progress bar).
- **Narration:** *"Bookmarks in Notion become write-only graveyards, and habit trackers strip away scientific context. **Osmosis** is a Knowledge-to-Lifestyle Compiler built on **Gemini 4 Carbon** and a 6-node stateful **LangGraph** DAG that turns saved Reels and X threads into a cognitive-load-governed circadian routine."*

### `0:15 – 0:35` · Live SSE Multi-Atom Split & Anti-Bro-Science Hype Filter
- **On Screen:**
  1. Click **`Multi-Tip Reel (3 Atoms)`** → watch live SSE pills (`extracting → validating → slotting → ready_for_triage`) → approve 3 protocols into `Upon Waking`, `Morning Ramp`, and `Deep Work`.
  2. Click **`Clickbait Hype Reel`** (`undiluted oregano oil`) → highlight **`RED FLAG` mucosal burn banner**, deterministic safety caveat, and automatic downgrade to **`Experiment`** routed into the **Incubator Queue** (`0` active habit pollution).
- **Narration:** *"Multi-point Reels stream over Server-Sent Events, split into strict Pydantic atoms, and pause at a mandatory LangGraph `interrupt()`. Clickbait miracle claims hit a PubMed plus deterministic safety gate—attaching red-flag advisories and downgrading them to bounded Incubator experiments."*

### `0:35 – 0:55` · Hybrid RRF Deduplication, NLI Conflict Card & Neo4j Lineage
- **On Screen:**
  1. Click **`Duplicate Merge (×2)`** → approve → point to **`×2 Evidence`** badge (`cosine >= 0.86`).
  2. Click **`16:8 Conflict Demo`** (`16:8 Fasting` vs. `35g Waking Protein`) → resolve via `Replace Existing Protocol` → switch to **`Relationship Graph (Neo4j)`** tab showing `CONTRADICTS: 1` and `ANCHORED_TO` edges, then toggle **Dark → Light** theme (`0` WCAG 2.1 AA violations).
- **Narration:** *"Hybrid Reciprocal Rank Fusion over `pgvector` and `tsvector` with cross-encoder reranking merges semantic duplicates into `×2 Evidence` and catches physiological contradictions like `16:8` fasting versus waking protein—preserving `CONTRADICTS` lineage in Neo4j."*

### `0:55 – 1:15` · Empirical Eval Rigor, Security Red-Teaming & PII-Scrubbed Telemetry
- **On Screen:** Split-screen terminal running `make eval`: `80`-label Binary Judge calibration (`TPR = 1.0000`, `TNR = 0.9250`), `100`-scenario frozen Golden Eval (`Split F1 = 0.9961`, `Dual-Axis Macro-F1 = 1.0000`, `Faithfulness = 0.9895`), and `25/25 (100%)` Promptfoo injection block rate.
- **Narration:** *"We drove strict 6-node exact match from `17.9%` to `95.5%` via `112`-trace open and axial error analysis, calibrated binary judges against `80` human labels, enforced `100%` Promptfoo red-team blocking, and scrubbed PII from OpenTelemetry spans at under `$0.0004` per capture."*

### `1:15 – 1:30` · Data Sovereignty: One-Click Portable Export & `0`-Residual Cascading Delete
- **On Screen:** Click **`Export My Data (JSON)`** → open **`Delete All My Data`** modal → click **`Confirm Cascading Delete`** → show status banner: **`0 residual records remaining across DB, Neo4j, R2 & caches`**.
- **Narration:** *"Every tenant is isolated via dual-layer PostgreSQL Row-Level Security, with one-click JSON export and verified zero-residual cascading delete across relational, vector, graph, and object stores. Try the zero-signup demo or inspect the full metrics ledger on GitHub."*
