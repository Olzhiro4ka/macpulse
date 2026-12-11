import { useEffect, useState } from 'react';
import { api } from './api';
import type { Snapshot } from './api';

export function useLive() {
  const [points, setPoints] = useState<Snapshot[]>([]);
  const [connected, setConnected] = useState(false);
  const [now, setNow] = useState(Date.now() / 1000);

  useEffect(() => {
    let open = true;
    let socket: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout>;
    let poll: AbortController | undefined;

    function receive(next: Snapshot) {
      if (!open) return;
      setPoints(current => {
        const previous = current.at(-1);
        if (previous?.captured_at === next.captured_at) return current;
        if (previous && previous.captured_at > next.captured_at) return current;
        return [...current.slice(-29), next];
      });
    }

    async function read() {
      if (poll) return;
      poll = new AbortController();
      try {
        receive(await api<Snapshot>('/api/live', { signal: poll.signal }));
      } catch {
        // Keep the last reading visible while the connection recovers.
      } finally {
        poll = undefined;
      }
    }

    function connect() {
      if (!open) return;
      const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      socket = new WebSocket(`${scheme}//${window.location.host}/ws`);
      socket.onopen = () => { if (open) setConnected(true); };
      socket.onmessage = event => {
        try {
          receive(JSON.parse(event.data) as Snapshot);
        } catch {
          socket?.close();
        }
      };
      socket.onclose = () => {
        if (!open) return;
        setConnected(false);
        retry = setTimeout(connect, 2000);
      };
      socket.onerror = () => socket?.close();
    }

    void read();
    connect();
    const clock = setInterval(() => {
      setNow(Date.now() / 1000);
      if (socket?.readyState !== WebSocket.OPEN) void read();
    }, 1000);

    return () => {
      open = false;
      poll?.abort();
      socket?.close();
      clearTimeout(retry);
      clearInterval(clock);
    };
  }, []);

  const snapshot = points.at(-1);
  const stale = snapshot != null && now - snapshot.captured_at > 6;
  return { snapshot, points, connected, stale };
}
