import { useState } from 'react';
import { sendChat } from '../api';
import type { Incident } from '../api';
import { Icon } from './Icon';

type Turn = { role: 'user' | 'assistant'; text: string; incidents?: Incident[]; tool?: string | null };
const initialSuggestions = ['High-severity inventory incidents', 'Open gateway timeouts', 'Duplicate record failures'];

export function CopilotPanel({ onOpenIncident }: { onOpenIncident: (incident: Incident) => Promise<void> }) {
  const [input, setInput] = useState('');
  const [waiting, setWaiting] = useState(false);
  const [suggestions, setSuggestions] = useState(initialSuggestions);
  const [turns, setTurns] = useState<Turn[]>([]);

  const ask = async (message: string) => {
    const value = message.trim();
    if (!value || waiting) return;
    setTurns(current => [...current, { role: 'user', text: value }]);
    setInput(''); setWaiting(true);
    try {
      const response = await sendChat(value);
      setTurns(current => [...current, { role: 'assistant', text: response.reply, incidents: response.incidents, tool: response.tool_call?.name }]);
      setSuggestions(response.suggestions.map(item => item.replace(/^Find |^Show |^Search for /, '')));
    } catch (error) {
      setTurns(current => [...current, { role: 'assistant', text: error instanceof Error ? error.message : 'The assistant could not search incidents.' }]);
    } finally { setWaiting(false); }
  };

  return <section className="assistant-shell">
    <div className="assistant-intro"><span className="assistant-icon"><Icon name="chat" size={22}/></span><div><h2>Ask SupportCopilot</h2><p>Search incidents by symptom, severity, or status.</p></div></div>
    {turns.length > 0 && <div className="chat-history" aria-live="polite">{turns.map((turn, index) => <div className={`chat-turn ${turn.role}`} key={`${turn.role}-${index}`}>
      <p>{turn.text}</p>{turn.tool && <small><Icon name="search" size={13}/> Searched incident database</small>}
      {turn.incidents?.map(incident => <button className="chat-result" key={incident.id} onClick={() => onOpenIncident(incident)}><span className={`severity severity-${incident.severity.toLowerCase()}`}>{incident.severity}</span><span><strong>{incident.title}</strong><small>{incident.source === 'SERVICENOW' ? `${incident.number} · ServiceNow` : incident.similarity == null ? incident.status : `${Math.round(Number(incident.similarity) * 100)}% semantic match`}</small></span><Icon name="arrow" size={17}/></button>)}
    </div>)}</div>}
    <form className="assistant-input" onSubmit={event => { event.preventDefault(); ask(input); }}><Icon name="search" size={19}/><input value={input} onChange={event => setInput(event.target.value)} placeholder="Find open high-severity inventory incidents" maxLength={500} aria-label="Ask SupportCopilot"/><button disabled={!input.trim() || waiting}>{waiting ? 'Searching' : 'Search'}</button></form>
    <div className="assistant-suggestions">{suggestions.map(suggestion => <button key={suggestion} onClick={() => ask(suggestion)}>{suggestion}</button>)}</div>
  </section>;
}
