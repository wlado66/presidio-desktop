import { useCallback, useEffect, useState } from 'react';
import { api, type Profile } from './api/client';

export function useProfiles() {
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setProfiles(await api.profiles());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);
  useEffect(() => {
    void reload();
  }, [reload]);
  return { profiles, error, reload };
}

/** Lista typów danych dostępnych w silniku; ponawia, dopóki silnik się uruchamia. */
export function useEntities(language: string) {
  const [entities, setEntities] = useState<string[]>([]);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      try {
        const list = await api.entities(language);
        if (active) setEntities(list);
      } catch {
        if (active) timer = setTimeout(load, 3000);
      }
    };
    void load();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [language]);
  return entities;
}
