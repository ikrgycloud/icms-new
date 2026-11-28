import { InMemoryWebStorage, UserManager, WebStorageStateStore } from 'oidc-client-ts';
import { setAccessToken } from './api';
import type { AuthConfig } from './types';

let manager: UserManager | undefined;

export function oidc(config: AuthConfig) {
  if (!config.issuer || !config.client_id) throw new Error('An enterprise browser client has not been configured.');
  if (!manager) {
    manager = new UserManager({
      authority: config.issuer,
      client_id: config.client_id,
      redirect_uri: `${location.origin}/auth/callback`,
      post_logout_redirect_uri: `${location.origin}/`,
      response_type: 'code',
      acr_values: config.required_acr ?? undefined,
      scope: 'openid profile',
      automaticSilentRenew: false,
      stateStore: new WebStorageStateStore({ store: sessionStorage }),
      userStore: new WebStorageStateStore({ store: new InMemoryWebStorage() }),
    });
    manager.events.addUserLoaded((user) => setAccessToken(user.access_token));
    manager.events.addUserUnloaded(() => setAccessToken());
    manager.events.addAccessTokenExpired(() => setAccessToken());
  }
  return manager;
}
