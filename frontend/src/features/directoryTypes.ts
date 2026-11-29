import type { Kind, RegistryItem, Scope } from '../services/types';

const academicScopes: Scope[] = ['group', 'institution', 'campus', 'department'];

export const DIRECTORY_TYPES: Record<Exclude<Kind, 'group'>, {
  title: string; singular: string; parent: Kind; scopes: Scope[]; academic?: true;
}> = {
  institution: { title: 'Institutions', singular: 'Institution', parent: 'group', scopes: ['group', 'institution'] },
  campus: { title: 'Campuses', singular: 'Campus', parent: 'institution', scopes: ['group', 'institution', 'campus'] },
  school: { title: 'Schools', singular: 'School', parent: 'campus', scopes: ['group', 'institution', 'campus'] },
  department: { title: 'Departments', singular: 'Department', parent: 'campus', scopes: ['group', 'institution', 'campus', 'department'] },
  program: { title: 'Programs', singular: 'Program', parent: 'department', scopes: academicScopes },
  room: { title: 'Rooms', singular: 'Room', parent: 'campus', scopes: ['group', 'institution', 'campus'] },
  regulation: { title: 'Regulations', singular: 'Regulation', parent: 'program', scopes: academicScopes, academic: true },
  'academic-year': { title: 'Academic years', singular: 'Academic year', parent: 'regulation', scopes: academicScopes, academic: true },
  semester: { title: 'Semesters', singular: 'Semester', parent: 'academic-year', scopes: academicScopes, academic: true },
  section: { title: 'Sections', singular: 'Section', parent: 'semester', scopes: academicScopes, academic: true },
  course: { title: 'Courses', singular: 'Course', parent: 'program', scopes: academicScopes, academic: true },
};

export function visibleDirectory(scope: Scope = 'group', academic = false) {
  return (Object.keys(DIRECTORY_TYPES) as (Exclude<Kind, 'group'>)[])
    .filter((kind) => !!DIRECTORY_TYPES[kind].academic === academic && DIRECTORY_TYPES[kind].scopes.includes(scope));
}


export function qualifiedChoice(item: RegistryItem) {
  return { id: item.id, name: [item.name, ...item.ancestor_names].join(' · ') };
}
