import { useState } from 'react';
import type { FormEvent } from 'react';
import { message, mutate } from './api';
import type { Process, Theme } from './api';
import { useResource } from './resources';
import { Confirm, Empty, Problem } from './shared';

interface Profile { id: number; name: string; applications: string[]; }
interface Preview { preview: string; targets: Process[]; can_apply: boolean; }
interface ApplyResult { pid: number; sent: boolean; detail?: string; }

export function Settings({ theme, setTheme }: { theme: Theme; setTheme: (theme: Theme) => void; }) {
  const { data: profiles, error: loadError, reload } = useResource<Profile[]>('/api/profiles');
  const [name, setName] = useState('');
  const [applications, setApplications] = useState('');
  const [preview, setPreview] = useState<Preview>();
  const [showConfirm, setConfirm] = useState(false);
  const [results, setResults] = useState<ApplyResult[]>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError('');
    try {
      await action();
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  function add(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      await mutate('/api/profiles', 'POST', { name, applications: applications.split(/[,\n]/).map(app => app.trim()).filter(Boolean) });
      setName(''); setApplications(''); reload();
    });
  }

  return <>
    <section className="panel padded">
      <h2>Оформление</h2>
      <label className="field">Тема<select value={theme} onChange={event => setTheme(event.target.value as Theme)}>
        <option value="system">Системная</option><option value="light">Светлая</option><option value="dark">Тёмная</option>
      </select></label>
    </section>
    <section className="panel padded">
      <h2>Профили приложений</h2>
      <form className="field-row" onSubmit={add}>
        <label className="field">Имя профиля<input required value={name} onChange={event => setName(event.target.value)} maxLength={128} placeholder="Экономия заряда" /></label>
        <label className="field grow">Приложения или Bundle ID через запятую
          <input required value={applications} onChange={event => setApplications(event.target.value)} maxLength={5200} placeholder="Music, com.apple.Safari" /></label>
        <button className="primary" disabled={busy}>Сохранить профиль</button>
      </form>
      {!showConfirm && (error || loadError) && <Problem>{error || loadError}</Problem>}
      {!profiles?.length && <Empty>Сохраните профиль, чтобы получить предпросмотр закрытия.</Empty>}
      <ul className="profiles">{profiles?.map(profile => <li key={profile.id}>
        <div><strong>{profile.name}</strong><p>{profile.applications.join(', ')}</p></div>
        <button disabled={busy} onClick={() => void run(async () => {
          setResults(undefined);
          setPreview(await mutate<Preview>(`/api/profiles/${profile.id}/preview`, 'POST'));
        })}>Предпросмотр {profile.name}</button>
        <button disabled={busy} onClick={() => void run(async () => {
          await mutate(`/api/profiles/${profile.id}`, 'DELETE');
          setPreview(undefined); reload();
        })}>Удалить</button>
      </li>)}</ul>
    </section>
    {preview && <section className="panel padded">
      <h2>Цели профиля</h2>
      {!preview.targets.length && <Empty>Запущенные приложения из списка не найдены.</Empty>}
      <ul className="targets">{preview.targets.map(row => <li key={row.pid}>
        <span>{row.name} · PID {row.pid}</span><strong>{row.can_signal ? 'SIGTERM' : 'Недоступно'}</strong>
      </li>)}</ul>
      <button className="danger" disabled={!preview.can_apply || busy} onClick={() => setConfirm(true)}>Закрыть выбранные приложения</button>
    </section>}
    {results && <section className="panel padded" role="status">
      <h2>Результат отправки SIGTERM</h2>
      <ul>{results.map(result => <li key={result.pid}>PID {result.pid} · {result.sent ? 'Сигнал отправлен' : result.detail}</li>)}</ul>
    </section>}
    {showConfirm && preview && <Confirm title="Закрыть приложения профиля?" busy={busy} confirmLabel="Отправить SIGTERM"
      onCancel={() => { setConfirm(false); setError(''); }} onConfirm={() => void run(async () => {
        setResults(await mutate<ApplyResult[]>('/api/profiles/apply', 'POST', { preview: preview.preview, confirm: true }));
        setPreview(undefined); setConfirm(false);
      })}>
      <p>Сигнал будет отправлен процессам из предпросмотра. Несохранённые данные могут быть потеряны.</p>
      {error && <Problem>{error}</Problem>}
    </Confirm>}
  </>;
}
