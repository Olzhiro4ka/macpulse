import { describe, expect, it } from 'vitest';
import type { Process } from './api';
import { compareProcesses, filterProcesses, processTree } from './process-model';

function row(pid: number, ppid: number, cpu: number | null): Process {
  return { pid, ppid, cpu, name: `Worker ${pid}`, app: 'Editor', rss: 100, user: 'demo',
    create_time: 1, bundle_id: null, can_signal: false };
}

describe('process presentation', () => {
  const rows = [row(3, 2, null), row(2, 1, 5), row(1, 0, 10)];
  it('filters process names, IDs, apps and users', () => {
    expect(filterProcesses(rows, '2', 'demo').map(p => p.pid)).toEqual([2]);
    expect(filterProcesses(rows, 'editor', 'other')).toEqual([]);
  });
  it('sorts descending and leaves unknown CPU at the end', () => {
    expect(rows.slice().sort((a, b) => compareProcesses(a, b, 'cpu', true)).map(p => p.pid)).toEqual([1, 2, 3]);
  });
  it('preserves hierarchy and shows each row once even with a cycle', () => {
    expect(processTree(rows).map(({ depth }) => depth)).toEqual([0, 1, 2]);
    expect(processTree([row(1, 2, 0), row(2, 1, 0)]).map(({ row }) => row.pid)).toEqual([1, 2]);
  });
});
