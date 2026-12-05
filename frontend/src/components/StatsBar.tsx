import type { Dashboard } from '../api';
import { Icon } from './Icon';

export function StatsBar({ dashboard }: { dashboard: Dashboard | null }) {
  const total = dashboard?.total ?? 0;
  const open = dashboard?.open ?? 0;
  return <section className="stats-strip" aria-label="Project summary">
    <article><span className="stat-icon"><Icon name="upload" size={19}/></span><div><small>Log uploads</small><strong>{dashboard?.uploads ?? '-'}</strong><em>Processed datasets</em></div></article>
    <article><span className="stat-icon"><Icon name="events" size={19}/></span><div><small>Normalized events</small><strong>{dashboard?.events ?? '-'}</strong><em>Ready for correlation</em></div></article>
    <article><span className="stat-icon"><Icon name="incidents" size={19}/></span><div><small>Incident load</small><strong>{dashboard ? `${open} open` : '-'}</strong><em>{dashboard ? `of ${total} total incidents` : 'No incident data'}</em></div></article>
  </section>;
}
