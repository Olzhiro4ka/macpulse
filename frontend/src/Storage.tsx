import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { api, bytes, message, mutate } from './api';
import { Empty, Meter, Problem } from './shared';

interface Scan {
  id: string;
  path: string;
  status: 'running' | 'cancelling' | 'cancelled' | 'partial' | 'complete';
  entries: number;
  files: number;
  bytes: number;
  errors: number;
  skipped_links: number;
  depth_limited: number;
  largest: { path: string; bytes: number }[];
  categories: Record<string, number>;
}

const labels = {
  running: 'Сканирование', cancelling: 'Остановка…', cancelled: 'Отменено',
  partial: 'Частичный результат', complete: 'Готово',
};

export function Storage({ demo }: { demo: boolean }) {
  const [path, setPath] = useState('');
  const [id, setId] = useState(() => sessionStorage.getItem('macpulse-scan'));
  const [result, setResult] = useState<Scan>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const scanning = result?.status === 'running' || result?.status === 'cancelling';
  const keepPolling = id != null && (!result || scanning);

  useEffect(() => {
    if (!keepPolling) return;
    const controller = new AbortController();
    async function read() {
      try {
        const summary = await api<Scan>(`/api/scans/${id}`, { signal: controller.signal });
        if (!controller.signal.aborted) {
          setResult(summary);
          setError('');
        }
      } catch (reason) {
        if (controller.signal.aborted) return;
        setError(message(reason));
        setId(null);
        sessionStorage.removeItem('macpulse-scan');
      }
    }
    void read();
    const timer = setInterval(read, 500);
    return () => { controller.abort(); clearInterval(timer); };
  }, [id, keepPolling]);

  async function start(event: FormEvent) {
    event.preventDefault();
    setPending(true);
    setError('');
    try {
      const job = await mutate<Scan>('/api/scans', 'POST', { path: demo ? '/demo' : path });
      sessionStorage.setItem('macpulse-scan', job.id);
      setResult(job);
      setId(job.id);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setPending(false);
    }
  }

  async function cancel() {
    setPending(true);
    try {
      const job = await mutate<Scan>(`/api/scans/${id}`, 'DELETE');
      setResult(job);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setPending(false);
    }
  }

  return <>
    <section className="panel padded">
      <h2>Анализ папки</h2>
      <form className="field-row" onSubmit={event => void start(event)}>
        <label className="field grow">Абсолютный путь
          <input value={demo ? '/demo' : path} readOnly={demo} onChange={event => setPath(event.target.value)} required maxLength={1024} placeholder="/Users/имя/Downloads" />
        </label>
        <button className="primary" disabled={pending || keepPolling}>Сканировать</button>
        {scanning && <button type="button" disabled={pending || result.status === 'cancelling'} onClick={() => void cancel()}>Отменить</button>}
      </form>
      {error && <Problem>{error}</Problem>}
      <p className="footnote">Размеры логические. Клоны, сжатие и общие блоки APFS влияют на физическое место. Символические ссылки пропускаются.</p>
    </section>
    {result ? <>
      <section className="panel padded">
        <h2 role="status">{labels[result.status]}</h2>
        <p className="footnote">{result.path} · {result.entries} объектов · {result.errors} ошибок · {result.skipped_links} ссылок пропущено
          {result.depth_limited > 0 && ` · ${result.depth_limited} папок за пределом глубины`}</p>
        <dl className="readings"><div><dt>Логический размер</dt><dd>{bytes(result.bytes)}</dd></div><div><dt>Файлы</dt><dd>{result.files}</dd></div></dl>
      </section>
      <div className="two-columns">
        <section className="panel table-panel"><div className="toolbar"><h2>Крупнейшие файлы</h2></div>
          {result.largest.length ? <div className="table-scroll"><table><thead><tr><th>Файл</th><th>Размер</th></tr></thead>
            <tbody>{result.largest.map(file => <tr key={file.path}><td title={file.path}>{file.path}</td><td>{bytes(file.bytes)}</td></tr>)}</tbody>
          </table></div> : <Empty>Файлы пока не найдены.</Empty>}
        </section>
        <section className="panel padded"><h2>Категории</h2>
          {Object.entries(result.categories).map(([category, size]) => <div className="category" key={category}>
            <p>{category}<strong>{bytes(size)}</strong></p><Meter value={result.bytes === 0 ? 0 : 100 * size / result.bytes} label={category} />
          </div>)}
          {!Object.keys(result.categories).length && <Empty>Категорий пока нет.</Empty>}
        </section>
      </div>
    </> : <Empty>Введите путь к папке, чтобы увидеть размеры и категории.</Empty>}
  </>;
}
