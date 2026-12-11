import type { Process } from './api';

export type Sort = 'cpu' | 'rss' | 'name' | 'pid' | 'user' | 'create_time';

export function filterProcesses(rows: Process[], query: string, owner: string): Process[] {
  const needle = query.trim().toLocaleLowerCase();
  return rows.filter(row =>
    (owner === '' || (row.user ?? 'Недоступно') === owner) &&
    [row.name, row.app, row.pid.toString()].some(value => value.toLocaleLowerCase().includes(needle)),
  );
}

export function compareProcesses(a: Process, b: Process, sort: Sort, descending: boolean) {
  const left = a[sort];
  const right = b[sort];
  if (left == null || right == null) return left == null ? (right == null ? 0 : 1) : -1;
  const cmp = typeof left === 'number' && typeof right === 'number'
    ? left - right : String(left).localeCompare(String(right), 'ru');
  return (descending ? -cmp : cmp) || a.pid - b.pid;
}

export function processTree(sorted: Process[]) {
  const byId = new Map(sorted.map(row => [row.pid, row]));
  const children = new Map<number, Process[]>();
  sorted.forEach(row => {
    if (row.pid === row.ppid || !byId.has(row.ppid)) return;
    const siblings = children.get(row.ppid) ?? [];
    siblings.push(row);
    children.set(row.ppid, siblings);
  });
  const result: { row: Process; depth: number }[] = [];
  const seen = new Set<number>();
  const append = (root: Process) => {
    const stack = [{ row: root, depth: 0 }];
    while (stack.length) {
      const current = stack.pop()!;
      if (seen.has(current.row.pid)) continue;
      seen.add(current.row.pid);
      result.push(current);
      for (const child of (children.get(current.row.pid) ?? []).slice().reverse()) {
        stack.push({ row: child, depth: current.depth + 1 });
      }
    }
  };
  sorted.filter(row => row.pid === row.ppid || !byId.has(row.ppid)).forEach(append);
  sorted.forEach(append);
  return result;
}
