import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Search } from 'lucide-react';
import { bytes, message, mutate, percent, unavailable } from './api';
import type { Process, Snapshot } from './api';
import { compareProcesses, filterProcesses, processTree } from './process-model';
import type { Sort } from './process-model';
import { Confirm, Empty, Problem } from './shared';

const columns: [Sort, string][] = [
  ['name', 'Процесс'], ['pid', 'PID'], ['cpu', 'CPU'], ['rss', 'RSS'],
  ['user', 'Владелец'], ['create_time', 'Запуск'],
];

export function Processes({ snapshot, stale }: { snapshot?: Snapshot; stale: boolean }) {
  const [query, setQuery] = useState('');
  const [owner, setOwner] = useState('');
  const [view, setView] = useState('list');
  const [sort, setSort] = useState<Sort>('cpu');
  const [descending, setDescending] = useState(true);
  const [limit, setLimit] = useState(60);
  const [target, setTarget] = useState<{ row: Process; kind: 'TERM' | 'KILL' }>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  const { sorted, owners, groups } = useMemo(() => {
    const rows = snapshot?.processes ?? [];
    const sorted = filterProcesses(rows, query, owner).sort((a, b) => compareProcesses(a, b, sort, descending));
    const owners = Array.from(new Set(rows.map(row => row.user ?? unavailable))).sort();
    const groups = new Map<string, Process[]>();
    sorted.forEach(row => {
      const key = row.bundle_id || row.app;
      const members = groups.get(key) ?? [];
      members.push(row);
      groups.set(key, members);
    });
    return { sorted, owners, groups };
  }, [snapshot, query, owner, sort, descending]);

  async function signal() {
    if (!target) return;
    const { row, kind } = target;
    setBusy(true);
    setError('');
    setStatus('');
    try {
      await mutate(`/api/processes/${row.pid}/signal`, 'POST', {
        create_time: row.create_time, signal: kind, confirm: `SIG${kind} ${row.pid}`,
      });
      setStatus(`SIG${kind} отправлен процессу ${row.pid}.`);
      setTarget(undefined);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  const cells = (row: Process, depth = 0) => <tr key={`${row.pid}-${row.create_time}`}>
    <td className="process-name" style={{ paddingInlineStart: `${16 + Math.min(depth, 12) * 13}px` }} title={row.app}>{row.name}</td>
    <td>{row.pid}</td><td>{percent(row.cpu)}</td><td>{bytes(row.rss)}</td>
    <td>{row.user ?? unavailable}</td>
    <td>{row.create_time == null ? unavailable : new Date(row.create_time * 1000).toLocaleString('ru-RU')}</td>
    <td className="row-actions">
      {row.can_signal
        ? <><button disabled={stale} onClick={() => { setError(''); setTarget({ row, kind: 'TERM' }); }}>Завершить</button>
          <button disabled={stale} className="force" onClick={() => { setError(''); setTarget({ row, kind: 'KILL' }); }}>Принудительно</button></>
        : <span>{snapshot?.mode === 'demo' ? 'Демо' : 'Защищён'}</span>}
    </td>
  </tr>;

  const header = <thead><tr>{columns.map(([key, title]) =>
    <th key={key} scope="col" aria-sort={key === sort ? descending ? 'descending' : 'ascending' : undefined}>
      <button onClick={() => {
        if (sort === key) setDescending(!descending);
        else { setSort(key); setDescending(key !== 'name' && key !== 'user'); }
      }}>{title}{sort === key && (descending ? <ArrowDown size={13} /> : <ArrowUp size={13} />)}</button>
    </th>)}
    <th scope="col">Действия</th>
  </tr></thead>;

  const items = view === 'tree' ? processTree(sorted) : sorted.map(row => ({ row, depth: 0 }));
  return <>
    <div className="panel table-panel">
      <div className="toolbar">
        <label className="search"><Search size={17} /><input type="search" aria-label="Найти процесс" placeholder="Имя, приложение или PID" value={query} onChange={event => { setQuery(event.target.value); setLimit(60); }} /></label>
        <label htmlFor="process-owner">Владелец <select id="process-owner" value={owner} onChange={event => { setOwner(event.target.value); setLimit(60); }}>
          <option value="">Все</option>{owners.map(value => <option key={value}>{value}</option>)}
        </select></label>
        <label htmlFor="process-view">Представление <select id="process-view" value={view} onChange={event => setView(event.target.value)}>
          <option value="list">Список</option><option value="tree">Дерево</option><option value="apps">Приложения</option>
        </select></label>
      </div>
      {status && <p role="status" className="feedback">{status}</p>}
      {sorted.length === 0 ? <Empty>{snapshot ? 'Процессы не найдены. Измените запрос или фильтр.' : 'Список процессов ещё собирается.'}</Empty>
        : view === 'apps' ? <div className="app-groups">{Array.from(groups.entries()).slice(0, limit).map(([key, rows]) => <details key={key}>
          <summary><strong>{rows[0].app}</strong><span>{rows.length} проц.</span><span>{percent(rows.reduce((sum, row) => sum + (row.cpu ?? 0), 0))} CPU</span>
            <span>{bytes(rows.reduce((sum, row) => sum + (row.rss ?? 0), 0))} RSS</span></summary>
          <div className="table-scroll"><table>{header}<tbody>{rows.map(row => cells(row))}</tbody></table></div>
        </details>)}</div>
          : <div className="table-scroll"><table>{header}<tbody>{items.slice(0, limit).map(({ row, depth }) => cells(row, depth))}</tbody></table></div>}
      {(view === 'apps' ? groups.size : sorted.length) > limit && <button className="more" onClick={() => setLimit(limit + 60)}>Показать ещё</button>}
    </div>
    <p className="footnote">100% CPU соответствует одному логическому ядру. Сумма RSS может повторно учитывать общие страницы памяти.</p>
    {target && <Confirm title={target.kind === 'TERM' ? 'Завершить процесс?' : 'Принудительно завершить процесс?'} busy={busy}
      onCancel={() => setTarget(undefined)} onConfirm={() => void signal()} confirmLabel={target.kind === 'TERM' ? 'Отправить SIGTERM' : 'Отправить SIGKILL'}>
      <p>{target.row.name}, PID {target.row.pid}. Несохранённые данные могут быть потеряны.</p>
      {target.kind === 'KILL' && <p>Процесс завершится без возможности обработать сигнал.</p>}
      {error && <Problem>{error}</Problem>}
    </Confirm>}
  </>;
}
