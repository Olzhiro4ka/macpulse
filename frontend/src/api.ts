export type Theme = 'system' | 'light' | 'dark';
export type Mode = 'native' | 'demo';

export interface Battery {
  percent: number | null;
  plugged: boolean | null;
  seconds_left: number | null;
  cycles: number | null;
  capacity_percent: number | null;
}

export interface System {
  cpu: number | null;
  cores: number[];
  ram_used: number;
  ram_total: number;
  swap_used: number;
  swap_total: number;
  disk_used: number;
  disk_total: number;
  disk_free: number;
  net_rx: number | null;
  net_tx: number | null;
  battery: Battery;
}

export interface RankedProcess {
  pid: number;
  name: string;
  cpu: number | null;
  rss: number | null;
  app: string;
}

export interface Process extends RankedProcess {
  ppid: number;
  user: string | null;
  create_time: number | null;
  bundle_id: string | null;
  can_signal: boolean;
}

export interface Snapshot {
  captured_at: number;
  mode: Mode;
  system: System;
  processes: Process[];
}

export interface HistoryPoint {
  id: number;
  captured_at: number;
  system: System;
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === 'string' ? body.detail : `Ошибка запроса (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export async function mutate<T>(path: string, method: string, payload?: unknown): Promise<T> {
  const { token } = await api<{ token: string }>('/api/session');
  return api<T>(path, {
    method,
    headers: { 'X-MacPulse-Token': token, 'Content-Type': 'application/json' },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
}

const numberFormat = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 });
const timeFormat = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
export const unavailable = 'Недоступно';
export const decimal = (n: number) => numberFormat.format(n);
export const percent = (n: number | null | undefined) => n == null ? unavailable : `${decimal(n)}%`;
export const time = (seconds: number) => timeFormat.format(seconds * 1000);

export function bytes(n: number | null | undefined) {
  if (n == null) return unavailable;
  const units = ['Б', 'КиБ', 'МиБ', 'ГиБ', 'ТиБ'];
  const unit = n > 0 ? Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024))) : 0;
  return `${decimal(n / 1024 ** unit)} ${units[unit]}`;
}

export const rate = (n: number | null | undefined) => n == null ? unavailable : `${bytes(n)}/с`;
export const message = (error: unknown) => error instanceof Error ? error.message : 'Операцию не удалось выполнить';
