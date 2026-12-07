import { useCallback, useEffect, useRef, useState } from "react";

export interface QueryState<T> { data: T | undefined; error: Error | undefined; loading: boolean; reload: () => Promise<void> }

/** Fetch on mount and when `key` changes; optionally poll. Stale responses are ignored. */
export function useQuery<T>(key: string, fetcher: () => Promise<T>, interval?: (data: T | undefined) => number | null): QueryState<T> {
  const [state, setState] = useState<{ key: string; data?: T; error?: Error; loading: boolean }>({ key, loading: true });
  const [tick, setTick] = useState(0);
  const fetchRef = useRef(fetcher);
  fetchRef.current = fetcher;
  const sequence = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++sequence.current;
    try {
      const data = await fetchRef.current();
      if (mine === sequence.current) setState({ key, data, loading: false });
    } catch (error) {
      if (mine === sequence.current) setState((s) => ({ key, data: s.key === key ? s.data : undefined, error: error as Error, loading: false }));
    } finally {
      if (mine === sequence.current) setTick((t) => t + 1);
    }
  }, [key]);

  useEffect(() => {
    void reload();
    return () => { sequence.current++; };
  }, [reload]);

  const current = state.key === key;
  const delay = current && interval ? interval(state.data) : null;
  useEffect(() => {
    if (!delay) return;
    const timer = setTimeout(() => void reload(), delay);
    return () => clearTimeout(timer);
  }, [delay, tick, reload]);

  return { data: current ? state.data : undefined, error: current ? state.error : undefined, loading: current ? state.loading : true, reload };
}
