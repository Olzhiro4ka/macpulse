import { useState } from 'react';
import type { FormEvent } from 'react';
import { decimal, message, mutate, time } from './api';
import { useResource } from './resources';
import { Empty, Problem } from './shared';

const metrics = {
  cpu: { label: 'CPU', unit: '%', direction: 'от' },
  swap_mib: { label: 'Swap', unit: 'МиБ', direction: 'от' },
  battery: { label: 'Заряд батареи', unit: '%', direction: 'до' },
  disk_gib: { label: 'Свободно на диске', unit: 'ГиБ', direction: 'до' },
};
type Metric = keyof typeof metrics;
interface Rule { id: number; metric: Metric; threshold: number; duration: number; cooldown: number; }
export interface RuleEvent { id: number; metric: Metric; value: number; captured_at: number; rule_id: number | null; }

export function describeEvent(event: RuleEvent) {
  const metric = metrics[event.metric];
  return `${metric.label} · ${decimal(event.value)} ${metric.unit}`;
}

export function Rules({ events }: { events?: RuleEvent[] }) {
  const { data: rules, error: loadError, reload } = useResource<Rule[]>('/api/rules');
  const [metric, setMetric] = useState<Metric>('cpu');
  const [threshold, setThreshold] = useState('80');
  const [duration, setDuration] = useState('10');
  const [cooldown, setCooldown] = useState('60');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function change(method: 'POST' | 'DELETE', id?: number) {
    setBusy(true);
    setError('');
    try {
      if (method === 'POST') {
        await mutate('/api/rules', method, { metric, threshold: Number(threshold), duration: Number(duration), cooldown: Number(cooldown) });
      } else {
        await mutate(`/api/rules/${id}`, method);
      }
      reload();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  function add(event: FormEvent) {
    event.preventDefault();
    void change('POST');
  }

  return <>
    <section className="panel padded">
      <h2>Новое правило</h2>
      <form className="field-row" onSubmit={add}>
        <label className="field">Метрика<select value={metric} onChange={event => setMetric(event.target.value as Metric)}>
          {Object.entries(metrics).map(([key, option]) => <option key={key} value={key}>{option.label}</option>)}
        </select></label>
        <label className="field">Порог {metrics[metric].direction}, {metrics[metric].unit}
          <input type="number" min="0" max={metrics[metric].unit === '%' ? 100 : 1000000} step="any" value={threshold} onChange={event => setThreshold(event.target.value)} required />
        </label>
        <label className="field">Длительность, с<input type="number" min="2" max="86400" value={duration} onChange={event => setDuration(event.target.value)} required /></label>
        <label className="field">Пауза, с<input type="number" min="2" max="604800" value={cooldown} onChange={event => setCooldown(event.target.value)} required /></label>
        <button className="primary" disabled={busy}>Добавить правило</button>
      </form>
      {(error || loadError) && <Problem>{error || loadError}</Problem>}
    </section>
    <section className="panel table-panel"><div className="toolbar"><h2>Активные правила</h2></div>
      {rules?.length ? <div className="table-scroll"><table><thead><tr><th>Метрика</th><th>Порог</th><th>Длительность</th><th>Пауза</th><th>Действия</th></tr></thead>
        <tbody>{rules.map(rule => <tr key={rule.id}><td>{metrics[rule.metric].label}</td>
          <td>{metrics[rule.metric].direction} {decimal(rule.threshold)} {metrics[rule.metric].unit}</td>
          <td>{rule.duration} с</td><td>{rule.cooldown} с</td>
          <td><button disabled={busy} onClick={() => void change('DELETE', rule.id)}>Удалить правило {rule.id}</button></td></tr>)}</tbody>
      </table></div> : <Empty>Активных правил пока нет.</Empty>}
    </section>
    <section className="panel table-panel">
      <div className="toolbar"><h2>Журнал срабатываний</h2></div>
      {events?.length ? <div className="table-scroll"><table><thead><tr><th>Дата и время</th><th>Показание</th></tr></thead>
        <tbody>{events.map(event => <tr key={event.id}><td>{new Date(event.captured_at * 1000).toLocaleDateString('ru-RU')} {time(event.captured_at)}</td>
          <td>{describeEvent(event)}</td></tr>)}</tbody>
      </table></div> : <Empty>Правила ещё не срабатывали.</Empty>}
    </section>
  </>;
}
