import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { fetchDashboard, fetchIncident, fetchIncidents, fetchServiceNowIncident, saveFeedback, searchAllIncidents, uploadLog, uploadSource } from './api';
import type { Dashboard, Incident, IncidentDetail, SourceUploadResult, UploadResult } from './api';
import { CopilotPanel } from './components/CopilotPanel';
import { FileDropzone } from './components/FileDropzone';
import { Icon } from './components/Icon';
import { IncidentWorkspace } from './components/IncidentWorkspace';
import type { IncidentFilters } from './components/IncidentWorkspace';
import { StatsBar } from './components/StatsBar';
import { WorkflowSteps } from './components/WorkflowSteps';

export function App() {
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [selected, setSelected] = useState<IncidentDetail | null>(null);
  const [logFile, setLogFile] = useState<File | null>(null);
  const [sourceFile, setSourceFile] = useState<File | null>(null);
  const [logResult, setLogResult] = useState<UploadResult | null>(null);
  const [sourceResult, setSourceResult] = useState<SourceUploadResult | null>(null);
  const [filters, setFilters] = useState<IncidentFilters>({ q: '', severity: '', status: '', scope: 'ALL' });
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [logProgress, setLogProgress] = useState<number | null>(null);
  const [sourceProgress, setSourceProgress] = useState<number | null>(null);
  const [searchWarning, setSearchWarning] = useState<string | null>(null);
  const [serviceNowStatus, setServiceNowStatus] = useState('not_requested');

  const loadDashboard = async () => setDashboard(await fetchDashboard());
  const loadLocalIncidents = async () => {
    const matches = await fetchIncidents();
    setIncidents(matches.map(item => ({ ...item, source: 'LOCAL' })));
    setSelected(null);
  };
  useEffect(() => {
    Promise.all([loadDashboard(), loadLocalIncidents()]).catch(error => setError(error.message));
  }, []);

  const submitLog = async (event: FormEvent) => {
    event.preventDefault();
    if (!logFile) return;
    setBusy('log'); setError(''); setLogResult(null); setLogProgress(0);
    try {
      setLogResult(await uploadLog(logFile, setLogProgress));
      await Promise.all([loadDashboard(), loadLocalIncidents()]);
    } catch (error) { setError(error instanceof Error ? error.message : 'Log upload failed.'); }
    finally { setBusy(''); setLogProgress(null); }
  };

  const submitSource = async (event: FormEvent) => {
    event.preventDefault();
    if (!sourceFile) return;
    setBusy('source'); setError(''); setSourceResult(null); setSourceProgress(0);
    try { setSourceResult(await uploadSource(sourceFile, setSourceProgress)); }
    catch (error) { setError(error instanceof Error ? error.message : 'Source upload failed.'); }
    finally { setBusy(''); setSourceProgress(null); }
  };

  const submitSearch = async (event: FormEvent) => {
    event.preventDefault(); setBusy('search'); setError('');
    try {
      const result = await searchAllIncidents(filters);
      setIncidents(result.incidents);
      setSelected(null);
      setSearchWarning(result.warning);
      setServiceNowStatus(result.sources.servicenow);
    }
    catch (error) { setError(error instanceof Error ? error.message : 'Incident search failed.'); }
    finally { setBusy(''); }
  };

  const openIncident = async (incident: Incident | string) => {
    setError('');
    const item = typeof incident === 'string' ? incidents.find(value => value.id === incident) : incident;
    try {
      const detail = item?.source === 'SERVICENOW'
        ? await fetchServiceNowIncident(item.external_id || item.number || item.id.replace('servicenow:', ''))
        : await fetchIncident(typeof incident === 'string' ? incident : incident.id);
      setSelected(detail);
      document.querySelector('.workspace')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
    catch (error) { setError(error instanceof Error ? error.message : 'Could not load the incident.'); }
  };

  return <div className="app-shell">
    <header className="topbar"><div className="brand"><span className="brand-mark"><Icon name="search" size={19}/></span><strong>SupportCopilot</strong></div><span className="header-context">Local investigation workspace</span></header>
    <main>
      <section className="workflow-hero">
        <div className="hero-copy"><h1>Turn noisy logs into reviewable evidence</h1><p>Add application context, upload logs, and investigate correlated failures with grounded recommendations.</p><WorkflowSteps/></div>
        <div className="upload-card">
          <form onSubmit={submitSource}><div className="upload-heading"><span>Step 1</span><strong>Add source context</strong><small>Optional</small></div><FileDropzone id="source-file" title="Drop source code here" hint="or browse a text-based source file · 100 MB max" accept=".py,.ts,.tsx,.js,.jsx,.java,.cs,.go,.sql,.yaml,.yml,.json,.xml,.properties,.conf,.md" file={sourceFile} onChange={file => { setSourceFile(file); setSourceResult(null); }} kind="code" disabled={Boolean(busy)}/>{busy === 'source' && sourceProgress !== null && <UploadProgress value={sourceProgress} processingLabel="Indexing source"/>}<button className={`action-button secondary ${sourceResult ? 'success' : ''}`} disabled={!sourceFile || Boolean(busy)}>{busy === 'source' ? <><span className="spinner"/>{sourceProgress !== null && sourceProgress < 100 ? `Uploading ${sourceProgress}%` : 'Indexing'}</> : sourceResult ? <><Icon name="check" size={17}/>Indexed</> : 'Index source file'}</button></form>
          <form onSubmit={submitLog}><div className="upload-heading"><span>Step 2</span><strong>Upload application logs</strong></div><FileDropzone id="log-file" title="Drop log file here" hint="or browse LOG, TXT, or JSONL · 100 MB max" accept=".log,.txt,.jsonl" file={logFile} onChange={file => { setLogFile(file); setLogResult(null); }} kind="file" disabled={Boolean(busy)}/>{busy === 'log' && logProgress !== null && <UploadProgress value={logProgress} processingLabel="Analyzing log"/>}<button className={`action-button primary ${logResult ? 'success' : ''}`} disabled={!logFile || Boolean(busy)}>{busy === 'log' ? <><span className="spinner"/>{logProgress !== null && logProgress < 100 ? `Uploading ${logProgress}%` : 'Analyzing'}</> : logResult ? <><Icon name="check" size={17}/>Investigation ready</> : 'Upload and investigate'}</button></form>
        </div>
      </section>

      {(error || logResult || sourceResult) && <div className={`workflow-message ${error ? 'error' : 'success'}`} role={error ? 'alert' : 'status'}>{error || (logResult ? `Created ${logResult.incident_count} incidents from ${logResult.event_count} normalized events.` : `Indexed ${sourceResult?.filename} in ${sourceResult?.chunk_count} source chunks.`)}</div>}
      <StatsBar dashboard={dashboard}/>
      <CopilotPanel onOpenIncident={incident => openIncident(incident)}/>
      <IncidentWorkspace incidents={incidents} selected={selected} filters={filters} onFilters={setFilters} onSearch={submitSearch} onOpen={openIncident} searchBusy={busy === 'search'} serviceNowStatus={serviceNowStatus} searchWarning={searchWarning} onFeedback={async (helpful, rating, comment) => { if (selected && selected.source !== 'SERVICENOW') await saveFeedback(selected.id, helpful, rating, comment); }}/>
    </main>
  </div>;
}

function UploadProgress({ value, processingLabel }: { value: number; processingLabel: string }) {
  return <div className="upload-progress" aria-live="polite"><span style={{ width: `${value}%` }}/><small>{value < 100 ? `Uploading ${value}%` : processingLabel}</small></div>;
}
