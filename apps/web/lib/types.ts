export type PrimitiveType =
  | "micro_habit"
  | "contextual_rule"
  | "experiment"
  | "mental_model";

export type ValidationLens = "empirical" | "technical" | "traditional";

export type AtomStatus =
  | "pending_triage"
  | "active"
  | "incubator"
  | "second_nature"
  | "archived"
  | "rejected";

export interface AtomItem {
  readonly id: string;
  readonly title: string;
  readonly claim_summary: string;
  readonly anchor_cue: string | null;
  readonly primitive_type: PrimitiveType;
  readonly status: AtomStatus;
  readonly domain_slug: string;
  readonly domain_name: string;
  readonly validation_lens: ValidationLens;
  readonly slot_key: string | null;
  readonly slot_label: string | null;
  readonly safety_caveat: string | null;
  readonly hype_flagged: boolean;
  readonly evidence_count: number;
  readonly automaticity_score: number;
  readonly created_at: string;
}

export interface LifestyleSlotItem {
  readonly id: string;
  readonly slot_key: string;
  readonly label: string;
  readonly zeitgeber_cue: string;
  readonly default_window: string;
  readonly max_active_capacity: number;
  readonly active_count: number;
  readonly sort_order: number;
  readonly active_atoms: AtomItem[];
  readonly second_nature_atoms: AtomItem[];
}

export interface DomainSummaryItem {
  readonly id: string;
  readonly slug: string;
  readonly name: string;
  readonly validation_lens: ValidationLens;
  readonly description: string;
  readonly sort_order: number;
  readonly active_count: number;
  readonly incubator_count: number;
  readonly second_nature_count: number;
  readonly mental_model_count: number;
  readonly atoms: AtomItem[];
}

export interface DashboardStats {
  readonly total_active_habits: number;
  readonly total_incubator_items: number;
  readonly total_second_nature: number;
  readonly total_mental_models: number;
  readonly mean_active_automaticity: number;
}

export interface DashboardData {
  readonly user_id: string;
  readonly slots: LifestyleSlotItem[];
  readonly incubator_queue: AtomItem[];
  readonly domains: DomainSummaryItem[];
  readonly stats: DashboardStats;
}

export interface ManualCapturePayload {
  readonly title: string;
  readonly claim_summary: string;
  readonly anchor_cue?: string;
  readonly domain_slug: string;
  readonly slot_key: string;
  readonly primitive_type: PrimitiveType;
}

export interface ManualCaptureResult {
  readonly capture_id: string;
  readonly atom: AtomItem;
  readonly overflow_routed: boolean;
  readonly placement_reason: string;
}

export interface CheckInResult {
  readonly atom: AtomItem;
  readonly previous_automaticity: number;
  readonly new_automaticity: number;
  readonly delta: number;
  readonly graduated: boolean;
  readonly promotion_candidate: AtomItem | null;
}

export interface SwapResult {
  readonly demoted_atom: AtomItem;
  readonly promoted_atom: AtomItem;
}

export type JobStage =
  | "queued"
  | "extracting"
  | "needs_user_assist"
  | "validating"
  | "slotting"
  | "ready_for_triage"
  | "approved"
  | "rejected";

export type AssistMode = "caption_paste" | "screenshot_ocr" | "voice_note";
export type MemoryAction = "new_atom" | "merge_duplicate" | "conflict_card";
export type ConflictResolution =
  | "replace_existing"
  | "run_experiment"
  | "keep_existing";

export interface CitationItem {
  readonly source: string;
  readonly identifier: string;
  readonly title: string;
  readonly url: string;
}

export interface StagedAtomProposal {
  readonly draft_id?: string;
  readonly title: string;
  readonly claim_summary: string;
  readonly anchor_cue: string;
  readonly domain_slug: string;
  readonly slot_key: string;
  readonly primitive_type: PrimitiveType;
  readonly validation_lens: ValidationLens;
  readonly red_flag_warning?: string | null;
  readonly safety_caveat: string | null;
  readonly evidence_badge?: string;
  readonly citations?: CitationItem[];
  readonly hype_flagged: boolean;
  readonly extracted_preview: string;
  readonly memory_action?: MemoryAction;
  readonly matched_atom_id?: string | null;
  readonly matched_atom_title?: string | null;
  readonly matched_atom_summary?: string | null;
  readonly similarity?: number;
  readonly nli_reason?: string | null;
}

export interface UrlCaptureAccepted {
  readonly job_id: string;
  readonly canonical_url: string;
  readonly url_hash: string;
  readonly source_type: string;
  readonly stage: JobStage;
  readonly cache_hit: boolean;
}

export interface SseStageFrame {
  readonly job_id: string;
  readonly stage: JobStage;
  readonly message: string;
  readonly elapsed_ms: number;
  readonly injection_blocked?: boolean;
  readonly assist_reason: string | null;
  readonly proposal: StagedAtomProposal | null;
  readonly proposals?: StagedAtomProposal[];
}

export interface IngestionJobSnapshot {
  readonly job_id: string;
  readonly canonical_url: string;
  readonly url_hash: string;
  readonly source_type: string;
  readonly stage: JobStage;
  readonly cache_hit: boolean;
  readonly extraction_tier: number;
  readonly injection_blocked?: boolean;
  readonly assist_reason: string | null;
  readonly proposal: StagedAtomProposal | null;
  readonly proposals?: StagedAtomProposal[];
}

export interface TriageDecisionResult {
  readonly job: IngestionJobSnapshot;
  readonly committed: ManualCaptureResult | null;
  readonly committed_atoms?: AtomItem[];
}

export interface GraphNodeItem {
  readonly id: string;
  readonly label: string;
  readonly kind: "atom" | "slot" | "domain";
  readonly status: string;
}

export interface GraphEdgeItem {
  readonly id: string;
  readonly source: string;
  readonly target: string;
  readonly relationship:
    | "ANCHORED_TO"
    | "IN_DOMAIN"
    | "CONTRADICTS"
    | "REINFORCES";
  readonly note: string | null;
}

export interface GraphExplorerData {
  readonly user_id: string;
  readonly nodes: GraphNodeItem[];
  readonly edges: GraphEdgeItem[];
  readonly contradiction_edge_count: number;
  readonly anchor_edge_count: number;
}

export interface UserDataExportBundle {
  readonly schema_version: string;
  readonly user_id: string;
  readonly exported_at: string;
  readonly slots: Record<string, unknown>[];
  readonly captures: Record<string, unknown>[];
  readonly atoms: Record<string, unknown>[];
  readonly action_events: Record<string, unknown>[];
  readonly graph: GraphExplorerData;
}

export interface CascadingDeleteReceipt {
  readonly user_id: string;
  readonly deleted_at: string;
  readonly deleted_captures: number;
  readonly deleted_atoms: number;
  readonly deleted_action_events: number;
  readonly deleted_slots: number;
  readonly deleted_graph_entities: number;
  readonly deleted_r2_objects: number;
  readonly deleted_jobs: number;
  readonly residual_records_remaining: number;
}
