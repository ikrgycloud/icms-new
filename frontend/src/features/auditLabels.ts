import type { AuditEntry } from '../services/types';

const eventLabels: Record<string, string> = {
  'group.created': 'Group created',
  'group.updated': 'Group settings updated',
  'institution.created': 'Institution added',
  'institution.updated': 'Institution updated',
  'campus.created': 'Campus added',
  'school.created': 'School added',
  'department.created': 'Department added',
  'program.created': 'Program added',
  'approval.template_published': 'Approval template published',
  'approval.submitted': 'Approval submitted',
  'approval.approve': 'Approval decision recorded',
  'admissions.created': 'Application recorded',
  'admissions.submit': 'Application sent for review',
  'student.enrolled': 'Student enrolled',
};
export const auditLabel = (event: AuditEntry) => eventLabels[event.action] ?? event.action.replace(/[._]/g, ' ');
