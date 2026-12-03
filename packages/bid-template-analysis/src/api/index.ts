export interface Project {
  id: string; name: string; section?: string; tender_file: string | null;
  tender_name?: string | null; material_files: { name: string; stored: string }[];
  duplicate_ignored?: string;
}
export interface Requirement {
  key: string; category: string; text: string; applicability?: string;
  sources: { page: number; quote: string; chunk_id?: string }[];
  review_flags?: string[];
  web_decision: { decision?: string; category?: string; text?: string };
}
export interface Check {
  check_id: string; requirement_id?: string; status: string; label?: string;
  domain?: 'qualification'|'performance'|'personnel'|'duration'; type?: string;
  requirement: string; reason: string; next_action: string;
  ai_review?: { suggestion: string; reason: string; source: string; subchecks: {
    name: string; expected: string; actual: string; result: string; evidence_id: string; quote: string }[] };
  tender_source?: { pages?: number[] };
  bid_evidence?: { draft_excerpt?: string; submission_excerpt?: string;
    material_refs?: { id?: string; source?: string; location?: string; excerpt?: string;
      source_sha256?: string; score?: number }[] };
  web_issue?: { status?: string; verdict?: string; owner?: string; note?: string };
}
export interface DraftSlot { id: string; label: string; value: string; source: string; status: string }
export interface DraftSection { id: string; title: string; content: string; slots: DraftSlot[]; source: string }
export interface DraftVolume { id: string; title: string; reviewed: boolean; sections: DraftSection[] }
export interface ScoringCriterion { id: string; group: string; domain: string; title: string; max_score: number;
  rule_text: string; method: string; source_pages: number[]; review_flags: string[];
  bands: { min: number; max: number; description: string }[];
  candidate_links: { key: string; decision: string }[] }
export interface ScoringStandard { status: string; total_score: number;
  groups: { name: string; max_score: number | null; item_score_sum: number;
    review_flags: string[]; items: string[] }[]; criteria: ScoringCriterion[];
  coverage: { chunks_failed?: unknown[] } }
export interface Detail {
  project: Project;
  job: { stage?: string; status: string; error?: string };
  stages: Record<string, boolean>;
  progress: { processed: number; failed: number; material_segments: number };
  extraction: { candidates: Requirement[]; coverage: Record<string, unknown> } | null;
  scoring_standard: ScoringStandard | null;
  material_ingest: { status: string; subject: string; file_count: number; new_components: number;
    files: { name: string; stored: string; chunks: number; cards: number; ocr_blocks: number;
      new_components: number; coverage?: Record<string, unknown>;
      rejected_cards?: Record<string, unknown[]>; failed_segments?: Record<string, unknown[]> }[] } | null;
  draft_workspace: { volumes: DraftVolume[] } | null;
  draft_resume_available: boolean;
  final_draft_ready: boolean;
  matrix: { no: number; requirement_id: string; text: string; target?: string; role?: string;
    source_pages?: number[]; material_matches?: { id: string; source?: string; location?: string }[]; draft?: string }[] | null;
  draft: { company_material_chunks?: number; files?: unknown[]; project?: string;
    technical_longform?: { status: string; characters: number }; status?: string } | null;
  check: { checks: Check[] } | null;
  check_workflow: { current: boolean; confirmed: boolean; materials_ready: boolean;
    confirmation?: { confirmed_at: string; checks: number; still_pending: number } | null };
  variants: { versions?: Record<string, { status: string; file_sha256?: Record<string, string> }>;
    comparison?: { version: string; document: string; changed_from_standard: boolean }[] } | null;
  review: { simulated_score?: number; maximum_technical_score?: number;
    findings?: { id: string; text: string; max_score: number; simulated_score: number | null;
      risk: string; next_action: string; response_location?: string;
      web_override?: { score: number; reviewer: string; reason: string } }[] } | null;
  files: { name: string; path: string; size: number }[];
  metrics: { candidate_count: number; check_count: number; categories: Record<string, number>;
    check_statuses: Record<string, number> };
}
const base = import.meta.env.QCLI_BID_TEMPLATE_ANALYSIS_API_BASE || '/api/module3';
async function call<T>(path: string, data?: unknown): Promise<T> {
  const response = await fetch(base + path, data === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  });
  const contentType = response.headers.get('Content-Type') || '';
  if (!contentType.includes('application/json')) throw Error(`接口返回异常：HTTP ${response.status}`);
  const result = await response.json();
  if (!response.ok) throw Error(result.error || `HTTP ${response.status}`);
  return result as T;
}
export const api = {
  health: () => call<{ status: string; api_version?: number }>('/health'),
  projects: () => call<{ projects: Project[] }>('/projects'),
  library: (q = '', category = '') => call<{ total: number; items: {
    id: string; category: string; kind: string; title: string; summary: string;
    subject: string; fields: Record<string,string>; quote: string; sha256: string;
    source_file: string; locations: string; ocr_sources: number; review_status: string }[];
    categories: Record<string, number> }>(`/library?q=${encodeURIComponent(q)}&category=${encodeURIComponent(category)}`),
  librarySource: (sha256: string) => `${base}/library-source?sha256=${encodeURIComponent(sha256)}`,
  create: (name: string, section = '') => call<Project>('/projects', { name, section }),
  detail: (id: string) => call<Detail>(`/${id}`),
  metadata: (id: string, section: string) => call<Project>(`/${id}/metadata`, { section }),
  requirement: (id: string, key: string, decision: string, category: string, text: string) =>
    call(`/${id}/requirement`, { key, decision, category, text }),
  draftWorkspace: (id: string, payload: Record<string, string>) =>
    call<{ changed: DraftSection | DraftSlot }>(`/${id}/draft-workspace`, payload),
  finalizeDraft: (id: string) => call<{ files: string[] }>(`/${id}/finalize-draft`, {}),
  issue: (id: string, checkId: string, status: string, verdict: string, owner: string, note: string) =>
    call(`/${id}/issue`, { check_id: checkId, status, verdict, owner, note }),
  confirmCheck: (id: string) => call(`/${id}/confirm-check`, {}),
  removeMaterial: (id: string, stored: string) => call(`/${id}/remove-material`, { stored }),
  score: (id: string, findingId: string, score: number, reviewer: string, reason: string) =>
    call(`/${id}/score`, { id: findingId, score, reviewer, reason }),
  upload: (id: string, kind: 'tender' | 'material', name: string, content: string) =>
    call<Project>(`/${id}/upload`, { kind, name, content }),
  resetUploads: (id: string) => call<{ project: Project; removed_tender: number;
    removed_materials: number; tender_retained: boolean }>(`/${id}/reset-uploads`, {}),
  run: (id: string, stage: string, options: Record<string, unknown> = {}) => call(`/${id}/${stage}`, options),
  source: (id: string, kind: 'tender' | 'material', stored = '') =>
    `${base}/${id}/source?kind=${kind}&stored=${encodeURIComponent(stored)}`,
  download: (id: string, path: string) => `${base}/${id}/download?path=${encodeURIComponent(path)}`,
};
