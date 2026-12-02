# Target Audience & Technical Distribution Plan (`docs/launch/marketing-plan.md`)

---

## 1. Audience Segmentation & Value Propositions

| Segment | Primary Persona | Core Hook | Proof Artifact They Inspect First |
| :--- | :--- | :--- | :--- |
| **Audience 1: Applied AI & Distributed Systems Engineers** | Software / ML Systems / Full-Stack AI Engineers | Production agentic architecture with real ablations, `112`-trace error analysis, `TPR`/`TNR`-calibrated binary judges, `100%` red-team defense, and `$0.00` deterministic CI. | `README.md` → `docs/metrics-ledger.md` → `docs/launch/case-study.md` → Zero-Signup Demo |
| **Audience 2: Multidisciplinary Learners & Quantified-Self Builders** | Engineers, researchers, biohackers saving `10+` Reels/threads weekly | Turn saved links into a realistic circadian routine (`Cap: 3/slot`) with PubMed bro-science filtering and NLI conflict detection. | Zero-Signup Live Demo (`Multi-Tip`, `Hype Reel`, `16:8 Conflict`) |

---

## 2. Channel-Specific Launch Assets (Ready to Publish)

### 2.1 Hacker News (`Show HN`)
- **Title:** `Show HN: Osmosis – Compile saved Reels and X threads into a circadian routine (LangGraph, pgvector)`
- **First Comment (Technical Framing):**
  - Why we built it: Saved bookmarks decay into write-only graveyards; habit trackers lack scientific context and overload willpower.
  - How it works: 3-tier multimodal waterfall (`SHA-256` URL cache → `yt-dlp`/FFmpeg/Whisper/`Gemini 4 Carbon` Vision OCR → graceful user-assist dropzone) feeding a 6-node stateful LangGraph compiler paused at `interrupt()` before mutating routines.
  - Engineering numbers from `docs/metrics-ledger.md`: Hybrid RRF + Reranker lifted retrieval `Precision@1` from `0.7667` (BM25) to `1.0000` (`Dedupe/Conflict F1 = 0.9327` in ablation, `0.9554` E2E); `112`-trace open/axial error analysis lifted 6-node exact match `17.86% → 95.54%`; `25/25 (100%)` Promptfoo injection block rate; dual-layer PostgreSQL `FORCE ROW LEVEL SECURITY` + one-click `0`-residual cascading delete.
  - Zero-signup demo has 1-click buttons for multi-atom splitting, miracle-cure red-flagging, `×2` duplicate merging, and `16:8` vs. waking-protein conflict resolution.

### 2.2 LinkedIn 7-Slide Engineering Carousel Outline (Audience 1)
1. **Slide 1:** *How We Engineered a Production Agentic Compiler (Without Vibes-Based Prompt Tuning)*
2. **Slide 2:** *Six-Layer Event-Driven Architecture & Breaking Simon Willison's Lethal Trifecta (`<untrusted_source>` + `Node 6 interrupt()` + `Postgres RLS`)*
3. **Slide 3:** *4-Way Retrieval Ablation on a Cryptographically Frozen 100-Case Dataset (`P@1: 0.7667 → 1.0000`)*
4. **Slide 4:** *Error Analysis First: Coding 112 Traces into 6 Axial Failure Modes (`17.86% → 95.54%`)*
5. **Slide 5:** *Why We Killed 1–5 Likert Judges: Binary PASS/FAIL Calibration (`TPR = 1.0000, TNR = 0.9250`) + Rogan-Gladen Correction*
6. **Slide 6:** *Two Pre-Release Production Catches: Over-Padded `4k+2` Base64 Smuggling & LiteLLM's `5.3 s` Cold-Start Stall*
7. **Slide 7:** *Repo Link, 90-Second Demo Video & Full `metrics-ledger.md`*

### 2.3 Reddit Technical Communities
- **`r/MachineLearning` / `r/LocalLLaMA`:** Deep dive on `1/\sqrt{L}` stem variance scaling, qrel unlabeled-positive decontamination, Rogan-Gladen judge bias correction, and `qwen2.5:3b-instruct-q4_K_M` local Ollama fallback.
- **`r/Productivity` / `r/Biohackers`:** Behavioral science angle—Chronobiological zeitgebers (`8` slots), Forgiving Automaticity EMA ($+4.5\%$ gain vs. $-2.5\%$ proportional decay, $80\%$ Second Nature graduation), and anti-bro-science PubMed grounding.

### 2.4 Technical Blog Post (`Substack` / `Medium` / `Dev.to`)
- Publish `docs/launch/case-study.md` verbatim with embedded Mermaid diagrams from `docs/architecture.md` and direct links to `evals/` reproduction scripts.
