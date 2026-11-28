import type { Kind, Scope } from '../services/types';

export const DIRECTORY_TYPES: Record<Exclude<Kind, 'group'>, {
  title: string; singular: string; parent: Kind; scopes: Scope[];
}> = {
  institution: { title: 'Institutions', singular: 'Institution', parent: 'group', scopes: ['group', 'institution'] },
  campus: { title: 'Campuses', singular: 'Campus', parent: 'institution', scopes: ['group', 'institution', 'campus'] },
  school: { title: 'Schools', singular: 'School', parent: 'campus', scopes: ['group', 'institution', 'campus'] },
  department: { title: 'Departments', singular: 'Department', parent: 'campus', scopes: ['group', 'institution', 'campus', 'department'] },
  program: { title: 'Programs', singular: 'Program', parent: 'department', scopes: ['group', 'institution', 'campus', 'department'] },
};

export function visibleDirectory(scope: Scope = 'group') {
  return (Object.keys(DIRECTORY_TYPES) as (Exclude<Kind, 'group'>)[])
    .filter((kind) => DIRECTORY_TYPES[kind].scopes.includes(scope));
}
