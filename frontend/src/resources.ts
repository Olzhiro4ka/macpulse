import { useEffect, useState } from 'react';
import { api, message } from './api';

export function useResource<T>(path: string, interval?: number) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState('');
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function read() {
      try {
        const value = await api<T>(path, { signal: controller.signal });
        if (!controller.signal.aborted) {
          setData(value);
          setError('');
        }
      } catch (reason) {
        if (!controller.signal.aborted) setError(message(reason));
      }
    }
    void read();
    const timer = interval ? setInterval(read, interval) : undefined;
    return () => { controller.abort(); clearInterval(timer); };
  }, [path, interval, revision]);

  return { data, error, reload: () => setRevision(value => value + 1) };
}
