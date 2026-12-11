import { ArrowDownLeft, ArrowUpRight, BatteryCharging, Cpu, Database, MemoryStick, Network } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { bytes, percent, rate, time, unavailable } from './api';
import type { Snapshot } from './api';
import type { LivePoint } from './live';
import { Empty, Meter } from './shared';

export function Overview({ snapshot, points }: { snapshot?: Snapshot; points: LivePoint[] }) {
  if (!snapshot) return <Empty>Ожидание первого снимка системы.</Empty>;
  const system = snapshot.system;
  const data = points.map(point => ({ at: time(point.captured_at), cpu: point.cpu }));
  const ram = 100 * system.ram_used / system.ram_total;
  const disk = 100 * system.disk_used / system.disk_total;

  return <>
    <section className="pulse panel" aria-labelledby="pulse-title">
      <div className="pulse-chart">
        <div className="section-heading">
          <div className="metric-icon"><Cpu size={21} /></div>
          <div><h2 id="pulse-title">Нагрузка CPU</h2><p>Последняя минута</p></div>
        </div>
        <div className="pulse-value">{percent(system.cpu)}</div>
        <div className="chart-container live-chart">
          <ResponsiveContainer>
            <AreaChart data={data} margin={{ left: 0, right: 12, top: 10, bottom: 0 }}>
              <defs><linearGradient id="cpu-fill" x1="0" x2="0" y1="0" y2="1">
                <stop offset="0%" stopColor="var(--accent)" stopOpacity={0.24} />
                <stop offset="100%" stopColor="var(--accent)" stopOpacity={0.03} />
              </linearGradient></defs>
              <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 5" />
              <XAxis dataKey="at" tick={{ fill: 'var(--muted)', fontSize: 11 }} minTickGap={32} tickLine={false} axisLine={false} />
              <YAxis domain={[0, 100]} width={43} tickFormatter={value => `${value}%`} tick={{ fill: 'var(--muted)', fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip formatter={value => percent(Number(value))} contentStyle={{ background: 'var(--surface)', borderColor: 'var(--line)', color: 'var(--ink)' }} />
              <Area name="CPU" type="monotone" dataKey="cpu" stroke="var(--accent)" fill="url(#cpu-fill)" strokeWidth={2} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="cores">
        <h3>Логические ядра <span>{system.cores.length || ''}</span></h3>
        {system.cores.length === 0 && <p>{unavailable}</p>}
        {system.cores.map((value, index) => <div className="core" key={index}>
          <span>{index + 1}</span><Meter value={value} label={`Ядро ${index + 1}`} /><strong>{percent(value)}</strong>
        </div>)}
      </div>
    </section>
    <div className="resource-grid">
      <section className="panel resource">
        <h2><MemoryStick size={18} /> Память</h2>
        <strong className="resource-value">{bytes(system.ram_used)}</strong>
        <p>из {bytes(system.ram_total)}</p>
        <Meter value={ram} label="Использование памяти" />
        <p>Swap {bytes(system.swap_used)} / {bytes(system.swap_total)}</p>
      </section>
      <section className="panel resource">
        <h2><Database size={18} /> Хранилище</h2>
        <strong className="resource-value">{bytes(system.disk_free)}</strong>
        <p>свободно из {bytes(system.disk_total)}</p>
        <Meter value={disk} label="Занятое место" />
        <p>Занято {bytes(system.disk_used)}</p>
      </section>
      <section className="panel resource">
        <h2><Network size={18} /> Сеть</h2>
        <p className="network"><ArrowDownLeft size={17} /> {rate(system.net_rx)} <span>приём</span></p>
        <p className="network"><ArrowUpRight size={17} /> {rate(system.net_tx)} <span>отправка</span></p>
        <p>Суммарно по интерфейсам</p>
      </section>
      <section className="panel resource">
        <h2><BatteryCharging size={18} /> Батарея</h2>
        <strong className="resource-value">{percent(system.battery.percent)}</strong>
        <p>{system.battery.plugged == null ? 'Питание недоступно' : system.battery.plugged ? 'От сети' : 'От батареи'}</p>
        {system.battery.percent != null && <Meter value={system.battery.percent} label="Заряд батареи" />}
      </section>
    </div>
  </>;
}
