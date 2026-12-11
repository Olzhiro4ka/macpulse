import { useState } from 'react';
import { BatteryCharging } from 'lucide-react';
import { api, message, percent, unavailable } from './api';
import type { Snapshot } from './api';
import { Empty, Meter, Problem } from './shared';

export function Battery({ snapshot }: { snapshot?: Snapshot }) {
  const [assertions, setAssertions] = useState<{ available: boolean; text: string }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function checkSleep() {
    setBusy(true);
    setError('');
    try {
      setAssertions(await api('/api/battery/assertions'));
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }

  const battery = snapshot?.system.battery;
  const remaining = battery?.seconds_left == null ? unavailable :
    `${Math.floor(battery.seconds_left / 3600)} ч ${Math.floor(battery.seconds_left % 3600 / 60)} мин`;
  return <>
    <section className="panel padded">
      <div className="section-heading"><span className="metric-icon"><BatteryCharging size={21} /></span>
        <div><h2>Состояние батареи</h2><p>Показания macOS</p></div>
      </div>
      {!battery ? <Empty>Ожидание снимка батареи.</Empty> : <>
        <div className="pulse-value">{percent(battery.percent)}</div>
        {battery.percent != null && <Meter value={battery.percent} label="Заряд батареи" />}
        <dl className="readings">
          <div><dt>Питание</dt><dd>{battery.plugged == null ? unavailable : battery.plugged ? 'От сети' : 'От батареи'}</dd></div>
          <div><dt>Системная оценка времени</dt><dd>{remaining}</dd></div>
          <div><dt>Циклы</dt><dd>{battery.cycles ?? unavailable}</dd></div>
          <div><dt>Ёмкость от проектной</dt><dd>{percent(battery.capacity_percent)}</dd></div>
        </dl>
      </>}
    </section>
    <section className="panel padded">
      <h2>Причины бодрствования</h2>
      <button onClick={() => void checkSleep()} disabled={busy}>{busy ? 'Проверяем…' : 'Проверить сон'}</button>
      {error && <Problem>{error}</Problem>}
      {assertions ? <pre>{assertions.text}</pre> : <Empty>Запустите проверку, чтобы увидеть активные ограничения сна.</Empty>}
    </section>
    <section className="panel padded"><h2>Датчики</h2>
      <dl className="readings">
        <div><dt>GPU</dt><dd>{unavailable}</dd></div><div><dt>Температура</dt><dd>{unavailable}</dd></div>
        <div><dt>Тепловое состояние</dt><dd>{unavailable}</dd></div>
      </dl>
    </section>
  </>;
}
