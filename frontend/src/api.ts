export interface Dashboard { uploads: number; events: number; total: number; open: number; critical: number }
export interface UploadResult { upload_id: string; filename: string; event_count: number; incident_count: number; rejected_line_count: number }
export interface SourceUploadResult { document_id: string; filename: string; chunk_count: number; warning: string }
export interface Incident { id: string; title: string; severity: string; status: string; first_seen: string; last_seen: string; event_count: number; confidence: string; similarity: number | null; source?: 'LOCAL' | 'SERVICENOW'; external_id?: string | null; number?: string | null }
export interface Finding { id: string; finding_type: string; statement: string; confirmed: boolean; evidence_event_ids: string[] }
export interface EvidenceEvent { id: string; line_number: number; occurred_at: string; severity: string; service: string; error_code: string; entity_id: string | null; correlation_id: string | null; message: string }
export interface KnowledgeReference { document_id: string; title: string; excerpt: string; relevance: number; used_in_generation: boolean; source_type: 'GUIDE' | 'SOURCE_CODE'; source_path: string | null; line_start: number | null; line_end: number | null; matched_line_number: number | null; matched_excerpt: string | null; match_type: 'EXACT_ERROR_CODE' | 'RELATED' | null }
export interface IncidentDetail extends Incident { summary: string; probable_cause: string; recommended_action: string; analysis_source: string; uncertainty_notice: string; events: EvidenceEvent[]; findings: Finding[]; references: KnowledgeReference[] }
export interface ChatResponse { reply: string; intent: string; tool_call: { name: string; arguments: Record<string, string | number | null> } | null; incidents: Incident[]; suggestions: string[] }
export interface UnifiedSearchResponse { incidents: Incident[]; sources: { local: string; servicenow: string }; warning: string | null }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: 'The service returned an error.' }));
    throw new Error(body.detail ?? `Request failed (${response.status}).`);
  }
  return response.json() as Promise<T>;
}

export const fetchDashboard = () => request<Dashboard>('/api/dashboard');
export const fetchIncidents = (filters: { q?: string; severity?: string; status?: string } = {}) => {
  const parameters = new URLSearchParams();
  if (filters.q) parameters.set('q', filters.q);
  if (filters.severity) parameters.set('severity', filters.severity);
  if (filters.status) parameters.set('status', filters.status);
  const suffix = parameters.size ? `?${parameters}` : '';
  return request<Incident[]>(`/api/incidents${suffix}`);
};
export const searchAllIncidents = (filters: { q?: string; severity?: string; status?: string; scope?: string } = {}) => {
  const parameters = new URLSearchParams();
  if (filters.q) parameters.set('q', filters.q);
  if (filters.severity) parameters.set('severity', filters.severity);
  if (filters.status) parameters.set('status', filters.status);
  parameters.set('scope', filters.scope || 'ALL');
  return request<UnifiedSearchResponse>(`/api/incidents/search/all?${parameters}`);
};
export const fetchIncident = (id: string) => request<IncidentDetail>(`/api/incidents/${encodeURIComponent(id)}`);
export const fetchServiceNowIncident = (id: string) => request<IncidentDetail>(`/api/servicenow/incidents/${encodeURIComponent(id)}`);

function upload<T>(path: string, file: File, onProgress?: (percent: number) => void): Promise<T> {
  const body = new FormData();
  body.append('file', file);
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', path);
    xhr.upload.onprogress = event => {
      if (event.lengthComputable) onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)));
    };
    xhr.onerror = () => reject(new Error('The upload could not reach the server.'));
    xhr.onload = () => {
      let payload: Record<string, unknown> = {};
      try { payload = JSON.parse(xhr.responseText || '{}') as Record<string, unknown>; } catch { /* use status fallback */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(payload as T);
      else reject(new Error(String(payload.detail || `Upload failed (${xhr.status}).`)));
    };
    xhr.send(body);
  });
}

export const uploadLog = (file: File, onProgress?: (percent: number) => void) => upload<UploadResult>('/api/logs/upload', file, onProgress);
export const uploadSource = (file: File, onProgress?: (percent: number) => void) => upload<SourceUploadResult>('/api/source/upload', file, onProgress);
export const sendChat = (message: string) => request<ChatResponse>('/api/chat', {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ message }),
});
export const saveFeedback = (id: string, helpful: boolean, rating: number, comment: string) => request<{ feedback_id: string }>(`/api/incidents/${encodeURIComponent(id)}/feedback`, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ helpful, rating, comment: comment || null }),
});
