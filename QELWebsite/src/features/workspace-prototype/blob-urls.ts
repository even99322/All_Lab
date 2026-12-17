import { useEffect, useState } from "react";
import { usePrototype } from "./prototype-data";
export function useBlobUrls(ids: string[]) {
  const { repository } = usePrototype(),
    [urls, setUrls] = useState<Record<string, string>>({}),
    key = [...new Set(ids)].sort().join(",");
  useEffect(() => {
    let active = true;
    const created: string[] = [];
    void Promise.all(
      key
        .split(",")
        .filter(Boolean)
        .map(async (id) => {
          try {
            const blob = await repository.blob(id),
              url = URL.createObjectURL(blob);
            created.push(url);
            return [id, url] as const;
          } catch {
            return [id, ""] as const;
          }
        }),
    ).then((pairs) => {
      if (active) setUrls(Object.fromEntries(pairs));
      else created.forEach((x) => URL.revokeObjectURL(x));
    });
    return () => {
      active = false;
      created.forEach((x) => URL.revokeObjectURL(x));
    };
  }, [key, repository]);
  return urls;
}
