import { useCallback, useEffect, useRef, useState } from "react";

export type ProxyTableEntry = {
  key: string;
  id?: string;
  url?: string;
  displayUrl: string;
  enabled: boolean;
};

export type ProxyAvailabilityResult = {
  ok: boolean;
  elapsed_ms: number;
  error: string;
  checkedAt: string;
};

export type ProxyTestOutcome = {
  ok: boolean;
  elapsed_ms: number;
  error: string;
  checked_at: string;
};

const PROXY_TEST_CONCURRENCY = 4;

export function useProxySelection(entries: ProxyTableEntry[]) {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(
    () => new Set<string>(),
  );

  useEffect(() => {
    const existing = new Set(entries.map((entry) => entry.key));
    setSelectedKeys((current) => {
      if (current.size === 0) return current;
      let changed = false;
      const next = new Set<string>();
      for (const key of current) {
        if (existing.has(key)) next.add(key);
        else changed = true;
      }
      return changed ? next : current;
    });
  }, [entries]);

  const toggleSelect = useCallback((key: string) => {
    setSelectedKeys((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const toggleSelectAll = useCallback(() => {
    setSelectedKeys((current) => {
      const allSelected =
        entries.length > 0 && entries.every((entry) => current.has(entry.key));
      if (allSelected) return new Set<string>();
      return new Set(entries.map((entry) => entry.key));
    });
  }, [entries]);

  const clearSelection = useCallback(() => {
    setSelectedKeys((current) => (current.size === 0 ? current : new Set()));
  }, []);

  const removeKeys = useCallback((keys: Iterable<string>) => {
    const remove = new Set(keys);
    setSelectedKeys((current) => {
      let changed = false;
      const next = new Set<string>();
      for (const key of current) {
        if (remove.has(key)) changed = true;
        else next.add(key);
      }
      return changed ? next : current;
    });
  }, []);

  const selectedEntries = entries.filter((entry) =>
    selectedKeys.has(entry.key),
  );
  return {
    selectedKeys,
    selectedEntries,
    toggleSelect,
    toggleSelectAll,
    clearSelection,
    removeKeys,
  };
}

export function useProxyAvailabilityTester({
  entries,
  testEntry,
  onStart,
  onError,
}: {
  entries: ProxyTableEntry[];
  testEntry: (entry: ProxyTableEntry) => Promise<ProxyTestOutcome>;
  onStart?: () => void;
  onError: (cause: unknown) => void;
}) {
  const [testingKeys, setTestingKeys] = useState<Set<string>>(
    () => new Set<string>(),
  );
  const [results, setResults] = useState<
    Record<string, ProxyAvailabilityResult>
  >({});
  const [lastCheckedAt, setLastCheckedAt] = useState("");

  const entriesRef = useRef(entries);
  entriesRef.current = entries;
  const testEntryRef = useRef(testEntry);
  testEntryRef.current = testEntry;
  const onStartRef = useRef(onStart);
  onStartRef.current = onStart;
  const onErrorRef = useRef(onError);
  onErrorRef.current = onError;
  const mountedRef = useRef(true);
  const testingRef = useRef<Set<string>>(new Set<string>());
  const queueRef = useRef<ProxyTableEntry[]>([]);
  const activeRef = useRef(0);
  const runQueueRef = useRef<() => void>(() => undefined);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const syncTesting = useCallback(() => {
    if (!mountedRef.current) return;
    setTestingKeys(new Set(testingRef.current));
  }, []);

  const runQueue = useCallback(() => {
    while (
      activeRef.current < PROXY_TEST_CONCURRENCY &&
      queueRef.current.length > 0
    ) {
      const entry = queueRef.current.shift();
      if (!entry) break;
      const stillListed =
        entriesRef.current.some((item) => item.key === entry.key) &&
        testingRef.current.has(entry.key);
      if (!stillListed) {
        testingRef.current.delete(entry.key);
        syncTesting();
        continue;
      }
      activeRef.current += 1;
      void testEntryRef
        .current(entry)
        .then((outcome) => {
          if (!mountedRef.current) return;
          const exists = entriesRef.current.some(
            (item) => item.key === entry.key,
          );
          if (!exists) return;
          setResults((current) => ({
            ...current,
            [entry.key]: {
              ok: Boolean(outcome.ok),
              elapsed_ms: Math.max(0, Number(outcome.elapsed_ms) || 0),
              error: outcome.error || "",
              checkedAt: outcome.checked_at || "",
            },
          }));
          if (outcome.checked_at) {
            setLastCheckedAt((current) =>
              !current || outcome.checked_at >= current
                ? outcome.checked_at
                : current,
            );
          }
        })
        .catch((cause) => {
          if (mountedRef.current) onErrorRef.current(cause);
        })
        .finally(() => {
          activeRef.current = Math.max(0, activeRef.current - 1);
          testingRef.current.delete(entry.key);
          if (mountedRef.current) {
            syncTesting();
            runQueueRef.current();
          }
        });
    }
  }, [syncTesting]);
  runQueueRef.current = runQueue;

  const testKeys = useCallback(
    (keys: Iterable<string>) => {
      const wanted = new Set(keys);
      if (wanted.size === 0) return;
      const targets = entriesRef.current.filter(
        (entry) => wanted.has(entry.key) && !testingRef.current.has(entry.key),
      );
      if (targets.length === 0) return;
      onStartRef.current?.();
      for (const entry of targets) {
        testingRef.current.add(entry.key);
        queueRef.current.push(entry);
      }
      syncTesting();
      runQueueRef.current();
    },
    [syncTesting],
  );

  const removeKeys = useCallback(
    (keys: Iterable<string>) => {
      const remove = new Set(keys);
      queueRef.current = queueRef.current.filter(
        (entry) => !remove.has(entry.key),
      );
      for (const key of remove) testingRef.current.delete(key);
      setResults((current) => {
        let changed = false;
        const next: Record<string, ProxyAvailabilityResult> = {};
        for (const [key, value] of Object.entries(current)) {
          if (remove.has(key)) changed = true;
          else next[key] = value;
        }
        return changed ? next : current;
      });
      syncTesting();
    },
    [syncTesting],
  );

  useEffect(() => {
    const existing = new Set(entries.map((entry) => entry.key));
    setResults((current) => {
      let changed = false;
      const next: Record<string, ProxyAvailabilityResult> = {};
      for (const [key, value] of Object.entries(current)) {
        if (existing.has(key)) next[key] = value;
        else changed = true;
      }
      return changed ? next : current;
    });
    let testingChanged = false;
    for (const key of Array.from(testingRef.current)) {
      if (!existing.has(key)) {
        testingRef.current.delete(key);
        testingChanged = true;
      }
    }
    if (testingChanged) syncTesting();
  }, [entries, syncTesting]);

  useEffect(() => {
    if (Object.keys(results).length === 0) setLastCheckedAt("");
  }, [results]);

  return {
    testingKeys,
    results,
    lastCheckedAt,
    testKeys,
    removeKeys,
  };
}
