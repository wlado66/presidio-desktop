import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { UNAUTHORIZED_EVENT, authApi, setCsrfToken, type Me } from './api/client';

interface AuthState {
  /** null = trwa sprawdzanie; 'offline' = usługa nie odpowiedziała (błąd lub limit czasu). */
  me: Me | null | 'offline';
  can: (permission: string) => boolean;
  signedIn: (me: Me) => void;
  logout: () => Promise<void>;
  /** Ponawia sprawdzenie sesji (ekran błędu startu). */
  retry: () => void;
}

const AuthContext = createContext<AuthState>({
  me: null,
  can: () => true,
  signedIn: () => undefined,
  logout: async () => undefined,
  retry: () => undefined,
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null | 'offline'>(null);

  const signedIn = useCallback((value: Me) => {
    setCsrfToken(value.csrf);
    setMe(value);
  }, []);

  const check = useCallback(() => {
    setMe(null);
    authApi.me().then(signedIn, () => setMe('offline'));
  }, [signedIn]);

  useEffect(() => {
    check();
    const onUnauthorized = () =>
      setMe((cur) =>
        cur && cur !== 'offline' && cur.mode === 'server'
          ? { ...cur, authenticated: false, csrf: null }
          : cur,
      );
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [check]);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } finally {
      setCsrfToken(null);
      setMe((cur) =>
        cur && cur !== 'offline' ? { ...cur, authenticated: false, csrf: null } : cur,
      );
    }
  }, []);

  // Bez odpowiedzi usługi nie ukrywamy ekranów; uprawnienia i tak sprawdza serwer.
  const can = useCallback(
    (permission: string) => !me || me === 'offline' || me.permissions.includes(permission),
    [me],
  );

  return (
    <AuthContext.Provider value={{ me, can, signedIn, logout, retry: check }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
