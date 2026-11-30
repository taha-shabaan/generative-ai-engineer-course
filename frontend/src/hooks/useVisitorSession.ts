import { useCallback, useEffect, useState } from 'react';
import {
  buildSupabaseGoogleOAuthUrl,
  extractOAuthAccessTokenFromHash,
  fetchAuthMe,
  logoutUser,
  signInWithGoogleToken,
} from '../api/auth';
import { envConfig } from '../config/env';
import type { VisitorIdentity } from '../types/domain';

export interface AuthApiAdapter {
  fetchAuthMe: typeof fetchAuthMe;
  signInWithGoogleToken: typeof signInWithGoogleToken;
  logoutUser: typeof logoutUser;
  extractOAuthAccessTokenFromHash: typeof extractOAuthAccessTokenFromHash;
  buildSupabaseGoogleOAuthUrl: typeof buildSupabaseGoogleOAuthUrl;
}

export interface UseVisitorSessionOptions {
  authApi?: AuthApiAdapter;
  supabaseUrl?: string;
  onSignedOut?: () => Promise<void> | void;
}

export interface VisitorSessionState {
  identity: VisitorIdentity | null;
  identityError: string | null;
  isAuthBusy: boolean;
  handleGoogleSignIn: () => void;
  handleSignOut: () => Promise<void>;
  incrementGuestTurnsUsed: (isNewThread: boolean) => void;
  refreshIdentity: () => Promise<VisitorIdentity | null>;
}

const DEFAULT_AUTH_API: AuthApiAdapter = {
  fetchAuthMe,
  signInWithGoogleToken,
  logoutUser,
  extractOAuthAccessTokenFromHash,
  buildSupabaseGoogleOAuthUrl,
};

/**
 * Manages Visitor Identity bootstrap, Supabase OAuth #access_token hash exchange,
 * Google sign-in/sign-out, and Guest Sandbox quota counter updates.
 */
export function useVisitorSession(
  options: UseVisitorSessionOptions = {},
): VisitorSessionState {
  const {
    authApi = DEFAULT_AUTH_API,
    supabaseUrl = envConfig.supabaseUrl,
    onSignedOut,
  } = options;

  const [identity, setIdentity] = useState<VisitorIdentity | null>(null);
  const [identityError, setIdentityError] = useState<string | null>(null);
  const [isAuthBusy, setIsAuthBusy] = useState(false);

  const refreshIdentity = useCallback(async () => {
    try {
      const data = await authApi.fetchAuthMe();
      setIdentity(data);
      setIdentityError(null);
      return data;
    } catch (err) {
      setIdentityError(err instanceof Error ? err.message : 'Unable to load visitor identity');
      return null;
    }
  }, [authApi]);

  useEffect(() => {
    let cancelled = false;

    const bootstrapSession = async () => {
      const oauthToken = authApi.extractOAuthAccessTokenFromHash(window.location.hash);
      if (oauthToken) {
        window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`);
        try {
          await authApi.signInWithGoogleToken(oauthToken);
        } catch (err) {
          if (!cancelled) {
            setIdentityError(err instanceof Error ? err.message : 'Google OAuth sign-in failed');
          }
        }
      }

      authApi
        .fetchAuthMe()
        .then((data) => {
          if (!cancelled) {
            setIdentity(data);
            setIdentityError(null);
          }
        })
        .catch((err) => {
          if (!cancelled) {
            setIdentityError(err instanceof Error ? err.message : 'Unable to load visitor identity');
          }
        });
    };

    void bootstrapSession();

    return () => {
      cancelled = true;
    };
  }, [authApi]);

  const handleGoogleSignIn = () => {
    if (!supabaseUrl) {
      setIdentityError('Configure VITE_SUPABASE_URL to enable Google OAuth.');
      return;
    }
    window.location.assign(authApi.buildSupabaseGoogleOAuthUrl(supabaseUrl, window.location.href));
  };

  const handleSignOut = async () => {
    setIsAuthBusy(true);
    try {
      await authApi.logoutUser();
      const nextIdentity = await authApi.fetchAuthMe();
      setIdentity(nextIdentity);
      setIdentityError(null);
      await onSignedOut?.();
    } catch (err) {
      setIdentityError(err instanceof Error ? err.message : 'Unable to sign out');
    } finally {
      setIsAuthBusy(false);
    }
  };

  const incrementGuestTurnsUsed = useCallback((isNewThread: boolean) => {
    setIdentity((prev) =>
      prev && prev.quota
        ? {
            ...prev,
            quota: {
              ...prev.quota,
              turnsUsed: prev.quota.turnsUsed + 1,
              threadsUsed: isNewThread ? prev.quota.threadsUsed + 1 : prev.quota.threadsUsed,
            },
          }
        : prev,
    );
  }, []);

  return {
    identity,
    identityError,
    isAuthBusy,
    handleGoogleSignIn,
    handleSignOut,
    incrementGuestTurnsUsed,
    refreshIdentity,
  };
}
