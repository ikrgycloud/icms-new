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
  'standing.requested': 'Student standing change sent for review',
  'standing.applied': 'Student standing changed',
  'assessment.created': 'Internal assessment created',
  'assessment.updated': 'Assessment settings updated',
  'assessment.marks_saved': 'Assessment marks saved',
  'assessment.submitted': 'Assessment results sent for review',
  'assessment.review_decided': 'Assessment result review completed',
  'assessment.published': 'Assessment results published',
  'course_results.submitted': 'Course results sent for review',
  'course_results.published': 'Course results and credits published',
};
export const auditLabel = (event: AuditEntry) => eventLabels[event.action] ?? event.action.replace(/[._]/g, ' ');
