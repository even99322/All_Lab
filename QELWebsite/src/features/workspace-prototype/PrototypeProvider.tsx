import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { prototypeRepository, type PrototypeRepository } from "./repository";
import type { PrototypeState } from "./types";
import { Context } from "./prototype-data";
export function PrototypeProvider({
  children,
  repository = prototypeRepository,
}: {
  children: ReactNode;
  repository?: PrototypeRepository;
}) {
  const [state, setState] = useState<PrototypeState | null>(null),
    [error, setError] = useState<unknown>(null),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    serial = useRef(0),
    alive = useRef(false);
  const refresh = useCallback(async () => {
    const seq = ++serial.current;
    try {
      const next = await repository.load();
      if (alive.current && seq === serial.current) {
        setState(next);
        setError(null);
      }
    } catch (e) {
      if (alive.current && seq === serial.current) setError(e);
    }
  }, [repository]);
  useEffect(() => {
    let mounted = true;
    alive.current = true;
    queueMicrotask(() => {
      if (mounted) void refresh();
    });
    const unsubscribe = repository.subscribe(() => void refresh());
    return () => {
      mounted = false;
      alive.current = false;
      unsubscribe();
    };
  }, [repository, refresh]);
  const run = useCallback(
    async <T,>(operation: () => Promise<T>, message = "") => {
      setBusy(true);
      setNotice("");
      try {
        const result = await operation();
        await refresh();
        setNotice(message);
        return result;
      } catch (e) {
        setError(e);
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    [refresh],
  );
  const value = useMemo(
    () => ({ state, error, notice, busy, repository, refresh, run }),
    [state, error, notice, busy, repository, refresh, run],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
