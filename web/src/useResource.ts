import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

/** Fetch JSON from the API; `reload()` refetches after a mutation. */
export function useResource<T>(url: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    api<T>(url).then(
      (result) => {
        if (!cancelled) {
          setData(result);
          setError("");
        }
      },
      (err: Error) => {
        if (!cancelled) setError(err.message);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [url, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  return { data, error, reload };
}
