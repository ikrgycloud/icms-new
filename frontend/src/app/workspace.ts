import { createContext, useContext } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api, params } from '../services/api';
import type { Access, AuthConfig, Named, Session } from '../services/types';

export const WorkspaceContext = createContext<{ session: Session; access?: Access; config: AuthConfig } | null>(null);

export function useWorkspace() {
  const workspace = useContext(WorkspaceContext);
  if (!workspace) throw new Error('A workspace is required');
  return workspace;
}

export function useCan(permission: string) {
  return useWorkspace().access?.permissions.includes(permission) ?? false;
}

export function useGroupQuery<T>(path: string, enabled = true) {
  const { access, session } = useWorkspace();
  return useQuery({
    queryKey: ['group', session.group_id, access?.id, path],
    queryFn: ({ signal }) => api<T>(`/groups/${session.group_id}${path}`, { grant: access?.id, signal }),
    enabled: enabled && !!session.group_id && !!access,
  });
}

export function useGroupWrite() {
  const { access, session } = useWorkspace();
  const client = useQueryClient();
  return async <T = void>(path: string, method: string, body?: unknown) => {
    const result = await api<T>(`/groups/${session.group_id}${path}`, { method, body, grant: access?.id });
    await Promise.all([
      client.invalidateQueries({ queryKey: ['group', session.group_id] }),
      client.invalidateQueries({ queryKey: ['session'] }),
    ]);
    return result;
  };
}

export function useInstitutions(enabled = true, q = '') {
  return useGroupQuery<Named[]>(`/institution-choices${params({ q })}`, enabled);
}
