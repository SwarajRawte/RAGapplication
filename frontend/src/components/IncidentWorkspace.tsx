import type { FormEvent, ReactNode } from 'react';
import type { Incident, IncidentDetail, KnowledgeReference } from '../api';
import { Icon } from './Icon';

export type IncidentFilters = { q: string; severity: string; status: string; scope: 'ALL' | 'LOCAL' | 'SERVICENOW' };
const shortDate = new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });

export function IncidentWorkspace({ incidents, selected, filters, onFilters, onSearch, onOpen, searchBusy, serviceNowStatus, searchWarning, onFeedback }: {
  incidents: Incident[]; selected: IncidentDetail | null; filters: IncidentFilters;
  onFilters: (filters: IncidentFilters) => void; onSearch: (event: FormEvent) => void;
  onOpen: (incident: Incident) => Promise<void>; searchBusy: boolean; serviceNowStatus: string; searchWarning: string | null;
  onFeedback: (helpful: boolean, rating: number, comment: string) => Promise<void>;
}) {
  return <section className="workspace">
    <div className="incident-list">
      <div className="section-title"><div><h2>Incidents</h2><p>Search local evidence and live ServiceNow records</p></div><div className="result-status"><span>{incidents.length} results</span>{serviceNowStatus !== 'not_requested' && <small className={serviceNowStatus}>{serviceNowStatus === 'available' ? 'ServiceNow connected' : 'ServiceNow unavailable'}</small>}</div></div>
      <form className="incident-search" onSubmit={onSearch}>
        <div className="search-field"><Icon name="search" size={17}/><input aria-label="Search incidents" value={filters.q} onChange={event => onFilters({ ...filters, q: event.target.value })} placeholder="Search symptoms or errors" maxLength={300}/></div>
        <select aria-label="Search source" value={filters.scope} onChange={event => onFilters({ ...filters, scope: event.target.value as IncidentFilters['scope'] })}><option value="ALL">Local + ServiceNow</option><option value="LOCAL">Local only</option><option value="SERVICENOW">ServiceNow only</option></select>
        <select aria-label="Severity" value={filters.severity} onChange={event => onFilters({ ...filters, severity: event.target.value })}><option value="">All severity</option><option>CRITICAL</option><option>HIGH</option><option>MEDIUM</option><option>LOW</option></select>
        <select aria-label="Status" value={filters.status} onChange={event => onFilters({ ...filters, status: event.target.value })}><option value="">All status</option><option>OPEN</option><option>INVESTIGATING</option><option>RESOLVED</option></select>
        <button disabled={searchBusy}>{searchBusy ? 'Searching' : 'Search'}</button>
      </form>
      {searchWarning && <div className="search-warning">Local results are shown. {searchWarning}.</div>}
      <div className="incident-rows">{incidents.length === 0 ? <div className="empty compact"><Icon name="search" size={28}/><h3>No matching incidents</h3><p>Adjust the filters or upload another log.</p></div> : incidents.map(item => <button className={`incident-row ${selected?.id === item.id ? 'active' : ''}`} key={item.id} onClick={() => onOpen(item)} aria-pressed={selected?.id === item.id}>
        <span className={`severity severity-${item.severity.toLowerCase()}`}>{item.severity}</span>
        <span className="incident-copy"><strong>{item.title}</strong><small>{item.source === 'SERVICENOW' ? `${item.number} · Live ServiceNow` : `${item.event_count} evidence events · ${shortDate.format(new Date(item.first_seen))}`}</small></span>
        <span className="incident-meta"><span className={`status status-${item.status.toLowerCase()}`}>{item.status}</span><small>{item.source === 'SERVICENOW' ? 'ServiceNow' : item.similarity == null ? `Confidence: ${item.confidence}` : `${Math.round(Number(item.similarity) * 100)}% match`}</small></span>
        <Icon name="arrow" size={17}/>
      </button>)}</div>
    </div>
    <Investigation detail={selected} onFeedback={onFeedback}/>
  </section>;
}

function Investigation({ detail, onFeedback }: { detail: IncidentDetail | null; onFeedback: (helpful: boolean, rating: number, comment: string) => Promise<void> }) {
  if (!detail) return <aside className="investigation empty detail-empty"><span className="empty-icon"><Icon name="empty" size={32}/></span><h3>Choose an incident</h3><p>Inspect its evidence, RAG context, probable cause, and recommended actions.</p></aside>;
  return <aside className="investigation">
    <div className="detail-header"><div><div className="detail-badges"><span className={`severity severity-${detail.severity.toLowerCase()}`}>{detail.severity}</span><span className={`status status-${detail.status.toLowerCase()}`}>{detail.status}</span>{detail.source === 'SERVICENOW' && <span className="external-badge">SERVICENOW</span>}</div><h2>{detail.title}</h2><p>{detail.summary}</p></div>{detail.source !== 'SERVICENOW' && <a className="export-link" href={`/api/incidents/${detail.id}/report`} download>Export report</a>}</div>
    <div className="notice">{detail.uncertainty_notice}</div>
    {detail.source !== 'SERVICENOW' && <DetailSection title="Confirmed findings"><ul>{detail.findings.map(finding => <li key={finding.id}><strong>{finding.finding_type.replaceAll('_', ' ')}</strong><span>{finding.statement}</span></li>)}</ul></DetailSection>}
    <div className="detail-columns"><DetailSection title="Probable cause"><p>{detail.probable_cause}</p></DetailSection><DetailSection title="Recommended action"><p>{detail.recommended_action}</p></DetailSection></div>
    {detail.source !== 'SERVICENOW' && <><DetailSection title="RAG context">{detail.references.length ? <ul>{detail.references.map(reference => <ReferenceItem key={reference.document_id} reference={reference}/>)}</ul> : <p>No related context was retrieved.</p>}</DetailSection>
    <DetailSection title="Evidence timeline"><div className="timeline">{detail.events.map(event => <article key={event.id}><time>{new Date(event.occurred_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</time><div><strong>{event.service} · {event.error_code}</strong><p>{event.message}</p><small>Line {event.line_number} · Evidence {event.id.slice(0, 8)}</small></div></article>)}</div></DetailSection>
    <FeedbackForm onFeedback={onFeedback}/></>}
  </aside>;
}

function ReferenceItem({ reference }: { reference: KnowledgeReference }) {
  const exact = reference.match_type === 'EXACT_ERROR_CODE';
  const matchLabel = exact ? 'Exact error-code match' : reference.match_type === 'RELATED' ? 'Related code match' : 'Indexed source context';
  const lineLabel = reference.matched_line_number ? `Line ${reference.matched_line_number}` : reference.line_start && reference.line_end ? `Lines ${reference.line_start}-${reference.line_end}` : 'Source chunk';
  return <li className={reference.source_type === 'SOURCE_CODE' ? 'source-reference' : ''}>
    <strong>{reference.title}</strong>
    {reference.source_type === 'SOURCE_CODE' ? <>
      <div className="source-match-heading"><span className={exact ? 'exact' : 'related'}>{matchLabel}</span><b>{lineLabel}</b></div>
      {reference.matched_excerpt ? <pre className="source-excerpt">{reference.matched_excerpt.split('\n').map((line, index) => <code className={reference.matched_line_number && line.trimStart().startsWith(`${reference.matched_line_number} |`) ? 'matched' : ''} key={index}>{line}</code>)}</pre> : <span>{reference.excerpt}</span>}
    </> : <span>{reference.excerpt}</span>}
    <small>{reference.source_type === 'SOURCE_CODE' ? `Source: ${reference.source_path}` : 'Troubleshooting guide'} · Similarity {Number(reference.relevance).toFixed(2)}{reference.used_in_generation ? ' · Used in generation' : ''}</small>
  </li>;
}

function DetailSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="detail-section"><h3>{title}</h3>{children}</section>;
}

function FeedbackForm({ onFeedback }: { onFeedback: (helpful: boolean, rating: number, comment: string) => Promise<void> }) {
  return <form className="feedback" onSubmit={async event => { event.preventDefault(); const data = new FormData(event.currentTarget); await onFeedback(data.get('helpful') === 'yes', Number(data.get('rating')), String(data.get('comment') ?? '')); }}><h3>Investigation feedback</h3><div className="feedback-fields"><select name="helpful" aria-label="Helpful"><option value="yes">Helpful</option><option value="no">Not helpful</option></select><select name="rating" aria-label="Rating"><option value="5">5 - Excellent</option><option value="4">4 - Good</option><option value="3">3 - Fair</option><option value="2">2 - Poor</option><option value="1">1 - Not useful</option></select></div><textarea name="comment" maxLength={1000} placeholder="Optional feedback"/><button>Save feedback</button></form>;
}
