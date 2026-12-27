"use client";
import { useCallback, useEffect, useState } from "react";

const KEY = "chart:ma:v1";
export type MaPrefs = { ma5: boolean; ma20: boolean };

/** Pilihan garis MA di grafik, disimpan di browser. Bawaan: keduanya mati. */
export function useMaPrefs() {
  const [prefs, setPrefs] = useState<MaPrefs>({ ma5: false, ma20: false });

  useEffect(() => {
    try {
      const v = JSON.parse(localStorage.getItem(KEY) ?? "{}");
      // Hydrate browser-persisted preferences after mount.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setPrefs({ ma5: v.ma5 === true, ma20: v.ma20 === true });
    } catch { /* storage diblokir / isi rusak: pakai bawaan */ }
  }, []);

  const toggle = useCallback((k: keyof MaPrefs) => {
    setPrefs((p) => {
      const next = { ...p, [k]: !p[k] };
      try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* abaikan */ }
      return next;
    });
  }, []);

  return { prefs, toggle };
}
