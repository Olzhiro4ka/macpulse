import { useEffect, useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, bytes, message, percent, rate, time } from './api';
import type { HistoryPoint, RankedProcess, System } from './api';
import { Empty, Problem } from './shared';

const ranges = [['1h', 'Час'], ['24h', 'Сутки'], ['7d', 'Неделя']] as const;
const metrics = {
  cpu: { label: 'CPU', read: (s: System) => s.cpu, format: percent },
  ram: { label: 'Память', read: (s: System) => s.ram_used, format: bytes },
  swap: { label: 'Swap', read: (s: System) => s.swap_used, format: bytes },
  disk: { label: 'Свободно на диске', read: (s: System) => s.disk_free, format: bytes },
  net_rx: { label: 'Сеть · приём', read: (s: System) => s.net_rx, format: rate },
  net_tx: { label: 'Сеть · отправка', read: (s: System) => s.net_tx, format: rate },
  battery: { label: 'Батарея', read: (s: System) => s.battery.percent, format: percent },
};

export function History() {
  const [range, setRange] = useState<(typeof ranges)[number][0]>('1h');
  const [metric, setMetric] = useState<keyof typeof metrics>('cpu');
  const [view, setView] = useState<{ range: string; points: HistoryPoint[] }>();
  const [sample, setSample] = useState<number>();
  const [processes, setProcesses] = useState<{ id: number; rows: RankedProcess[] }>();
  const [error, setError] = useState('');
  const [processError, setProcessError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    async function read() {
      try {
        const points = await api<HistoryPoint[]>(`/api/history?range=${range}`, { signal: controller.signal });
        setView({ range, points });
        setError('');
      } catch (reason) {
        if (!controller.signal.aborted) setError(message(reason));
      }
    }
    void read();
    const timer = setInterval(read, 30_000);
    return () => { controller.abort(); clearInterval(timer); };
  }, [range]);

  const points = view?.range === range ? view.points : undefined;
  const active = points?.find(point => point.id === sample) ?? points?.at(-1);
  const id = active?.id;

  useEffect(() => {
    if (id == null) return;
    const controller = new AbortController();
    api<RankedProcess[]>(`/api/history/${id}/processes`, { signal: controller.signal })
      .then(rows => { setProcesses({ id, rows }); setProcessError(''); })
      .catch(reason => { if (!controller.signal.aborted) setProcessError(message(reason)); });
    return () => controller.abort();
  }, [id]);

  const configuration = metrics[metric];
  const data = points?.map(point => ({
    at: range === '1h' ? time(point.captured_at) : new Date(point.captured_at * 1000).toLocaleString('ru-RU', {
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit',
    }),
    value: configuration.read(point.system),
  }));

  return <>
    <section className="panel history-panel">
      <div className="toolbar">
        <div className="segments" role="group" aria-label="Диапазон истории">
          {ranges.map(([key, title]) => <button key={key} aria-pressed={key === range} onClick={() => {
            setRange(key); setSample(undefined); setError('');
          }}>{title}</button>)}
        </div>
        <label>Метрика <select value={metric} onChange={event => setMetric(event.target.value as keyof typeof metrics)}>
          {Object.entries(metrics).map(([key, value]) => <option key={key} value={key}>{value.label}</option>)}
        </select></label>
      </div>
      {error && <Problem>{error}</Problem>}
      {!data?.length ? <Empty>{points ? 'В этом диапазоне снимков пока нет. Сбор выполняется раз в 30 секунд.' : 'Загружаем историю…'}</Empty>
        : data.every(point => point.value === null) ? <Empty>Для этой метрики нет доступных значений.</Empty>
          : <div className="chart-container history-chart">
            <ResponsiveContainer>
              <LineChart data={data} margin={{ left: 4, right: 24, top: 16, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 5" />
                <XAxis dataKey="at" tick={{ fill: 'var(--muted)', fontSize: 11 }} minTickGap={45} />
                <YAxis width={78} domain={metric === 'cpu' || metric === 'battery' ? [0, 100] : [0, 'auto']}
                  tickFormatter={configuration.format} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
                <Tooltip formatter={value => configuration.format(Number(value))}
                  contentStyle={{ background: 'var(--surface)', borderColor: 'var(--line)', color: 'var(--ink)' }} />
                <Line name={configuration.label} type="monotone" dataKey="value" stroke="var(--accent)" strokeWidth={2}
                  dot={data.length < 2} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>}
    </section>
    <section className="panel table-panel">
      <div className="toolbar"><h2>Top-20 процессов</h2>{active && <label>Снимок <select value={id} onChange={event => setSample(Number(event.target.value))}>
        {points?.slice().reverse().map(point => <option key={point.id} value={point.id}>
          {new Date(point.captured_at * 1000).toLocaleString('ru-RU')}
        </option>)}
      </select></label>}</div>
      {processError && <Problem>{processError}</Problem>}
      {processes && processes.id === id && processes.rows.length
        ? <div className="table-scroll"><table><thead><tr><th>Процесс</th><th>PID</th><th>CPU</th><th>RSS</th></tr></thead>
          <tbody>{processes.rows.map(row => <tr key={row.pid}><td>{row.name}</td><td>{row.pid}</td><td>{percent(row.cpu)}</td><td>{bytes(row.rss)}</td></tr>)}</tbody>
        </table></div> : <Empty>{id ? 'Для снимка пока нет списка процессов.' : 'Выберите снимок, когда появится история.'}</Empty>}
    </section>
  </>;
}
