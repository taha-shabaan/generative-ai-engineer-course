import { useCallback, useEffect, useState } from 'react';
import {
  buildSupabaseGoogleOAuthUrl,
  completeGoogleWorkspaceCallback,
  connectGoogleWorkspace,
  disconnectGoogleWorkspace,
  extractOAuthAccessTokenFromHash,
  extractOAuthCallbackFromUrl,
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
  extractOAuthCallbackFromUrl?: typeof extractOAuthCallbackFromUrl;
  buildSupabaseGoogleOAuthUrl: typeof buildSupabaseGoogleOAuthUrl;
  connectGoogleWorkspace?: typeof connectGoogleWorkspace;
  completeGoogleWorkspaceCallback?: typeof completeGoogleWorkspaceCallback;
  disconnectGoogleWorkspace?: typeof disconnectGoogleWorkspace;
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
  handleConnectWorkspace: () => Promise<void>;
  handleDisconnectWorkspace: () => Promise<void>;
  dismissIdentityError: () => void;
  incrementGuestTurnsUsed: (isNewThread: boolean) => void;
  refreshIdentity: () => Promise<VisitorIdentity | null>;
}

const DEFAULT_AUTH_API: AuthApiAdapter = {
  fetchAuthMe,
  signInWithGoogleToken,
  logoutUser,
  extractOAuthAccessTokenFromHash,
  extractOAuthCallbackFromUrl,
  buildSupabaseGoogleOAuthUrl,
  connectGoogleWorkspace,
  completeGoogleWorkspaceCallback,
  disconnectGoogleWorkspace,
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
      let oauthError: string | null = null;
      const callback = authApi.extractOAuthCallbackFromUrl
        ? authApi.extractOAuthCallbackFromUrl(window.location.hash, window.location.search)
        : (() => {
            const accessToken = authApi.extractOAuthAccessTokenFromHash(window.location.hash);
            if (accessToken) {
              return { accessToken, error: null, hasCallbackParams: true };
            }
            const sp = new URLSearchParams(window.location.search);
            const code = sp.get('code');
            const state = sp.get('state');
            if (code && state) {
              return {
                accessToken: null,
                workspaceCode: code,
                workspaceState: state,
                error: null,
                hasCallbackParams: true,
              };
            }
            return { accessToken: null, error: null, hasCallbackParams: false };
          })();

      const redirectUri = `${window.location.origin}${window.location.pathname}`;
      if (callback.hasCallbackParams) {
        const cleanParams = new URLSearchParams(window.location.search);
        cleanParams.delete('code');
        cleanParams.delete('state');
        cleanParams.delete('scope');
        cleanParams.delete('error');
        cleanParams.delete('error_description');
        const nextSearch = cleanParams.toString();
        window.history.replaceState(
          null,
          '',
          `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ''}`,
        );
      }

      if (callback.error) {
        oauthError = callback.error;
        if (!cancelled) {
          setIdentityError(oauthError);
        }
      } else if (callback.accessToken) {
        try {
          await authApi.signInWithGoogleToken(callback.accessToken);
        } catch (err) {
          oauthError = err instanceof Error ? err.message : 'Google OAuth sign-in failed';
          if (!cancelled) {
            setIdentityError(oauthError);
          }
        }
      } else if (callback.workspaceCode && callback.workspaceState && authApi.completeGoogleWorkspaceCallback) {
        try {
          await authApi.completeGoogleWorkspaceCallback(
            callback.workspaceCode,
            callback.workspaceState,
            redirectUri,
          );
        } catch (err) {
          oauthError = err instanceof Error ? err.message : 'Google Workspace linking failed';
          if (!cancelled) {
            setIdentityError(oauthError);
          }
        }
      }

      authApi
        .fetchAuthMe()
        .then((data) => {
          if (!cancelled) {
            setIdentity(data);
            if (!oauthError) {
              setIdentityError(null);
            }
          }
        })
        .catch((err) => {
          if (!cancelled && !oauthError) {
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

  const handleConnectWorkspace = async () => {
    if (!authApi.connectGoogleWorkspace) {
      return;
    }
    setIsAuthBusy(true);
    try {
      const redirectUri = `${window.location.origin}${window.location.pathname}`;
      const { auth_url } = await authApi.connectGoogleWorkspace(redirectUri);
      window.location.assign(auth_url);
    } catch (err) {
      setIdentityError(err instanceof Error ? err.message : 'Unable to start Google Workspace OAuth');
      setIsAuthBusy(false);
    }
  };

  const handleDisconnectWorkspace = async () => {
    if (!authApi.disconnectGoogleWorkspace) {
      return;
    }
    setIsAuthBusy(true);
    try {
      const status = await authApi.disconnectGoogleWorkspace();
      setIdentity((prev) =>
        prev
          ? {
              ...prev,
              workspaceConnected: status.connected,
              workspaceScopes: status.scopes,
            }
          : prev,
      );
      setIdentityError(null);
    } catch (err) {
      setIdentityError(err instanceof Error ? err.message : 'Unable to disconnect Google Workspace');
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

  const dismissIdentityError = useCallback(() => {
    setIdentityError(null);
  }, []);

  return {
    identity,
    identityError,
    isAuthBusy,
    handleGoogleSignIn,
    handleSignOut,
    handleConnectWorkspace,
    handleDisconnectWorkspace,
    dismissIdentityError,
    incrementGuestTurnsUsed,
    refreshIdentity,
  };
}
