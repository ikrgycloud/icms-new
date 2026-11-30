export type Scope = 'group' | 'institution' | 'campus' | 'department';
export type AcademicKind = 'regulation' | 'academic-year' | 'semester' | 'section' | 'course';
export type Kind = Scope | 'school' | 'program' | 'room' | AcademicKind;
export type AuthConfig = { mode: 'local' | 'oidc'; issuer: string | null; client_id: string | null; required_acr: string | null };

export interface Access {
  id: string;
  role: string;
  role_id: string | null;
  permissions: string[];
  scope_kind: Scope;
  scope_id: string;
  scope_name: string;
}
export interface Session {
  username: string;
  user_id: string;
  group_id: string | null;
  platform: boolean;
  access: Access[];
}
export interface Named { id: string; name: string }
export type RoomKind = 'classroom' | 'laboratory';

export interface RegistryItem extends Named {
  active: boolean;
  effective_active: boolean;
  version: number;
  parent_id: string | null;
  parent_name: string | null;
  ancestor_names: string[];
  institution_id: string | null;
  campus_id: string | null;
  category: string | null;
  city: string | null;
  school_id: string | null;
  starts_on: string | null;
  ends_on: string | null;
  code: string | null;
  credits: string | null;
  room_kind: RoomKind | null;
  room_capacity: number | null;
}
export interface RegistryPage { items: RegistryItem[]; total: number }
export interface Page<T> { items: T[]; has_more: boolean }
export interface Overview {
  group: RegistryItem;
  directory: Partial<Record<Kind, { total: number; active: number }>>;
  activity: AuditEntry[];
}
export interface AuditEntry {
  sequence: number;
  occurred_at: string;
  role: string;
  action: string;
  entity_id: string;
  request_id: string;
  data: Record<string, unknown>;
  digest: string;
}
export interface Account { id: string; username: string; active: boolean; owner: boolean }
export interface Role extends Named { permissions: string[] }
export interface Grant {
  id: string;
  user_id: string;
  role_id: string;
  scope_kind: Scope;
  scope_id: string;
  starts_at: string;
  ends_at: string | null;
  revoked_at: string | null;
}
export interface AccessRegistry {
  users: Account[];
  has_more_users: boolean;
  roles: Role[];
  grants: Grant[];
  permissions: Record<string, string>;
}
export interface Stage { label: string; role_id: string | null }
export interface Template { id: string; key: string; name: string; version: number; stages: Stage[] }
export interface Approval {
  id: string;
  title: string;
  institution_id: string;
  institution_name: string;
  submitted_at: string;
  status: string;
  stage: number;
  current_stage: string;
  version: number;
  template: Template;
}
export type DecisionAction = 'approve' | 'return' | 'reject' | 'cancel';
export type AttendanceMark = 'present' | 'late' | 'absent' | 'excused';
export interface AttendanceCorrection {
  approval_id: string;
  student_id: string;
  student_name: string;
  registration_number: string;
  course_code: string;
  session_date: string;
  previous_mark: AttendanceMark;
  requested_mark: AttendanceMark;
  reason: string;
  status: string;
  submitted_at: string;
}
export interface ApprovalDetail extends Approval {
  application_id: string | null;
  attendance_correction: AttendanceCorrection | null;
  assessment_review: { assessment_id: string; title: string; course_code: string; course_name: string; submitted_version: number } | null;
  course_review: { batch_id: string; offering_id: string; course_code: string; course_name: string; roster_count: number } | null;
  rollover_review: { rollover_id: string; source_name: string; target_name: string; student_count: number; reversal_reason: string | null } | null;
  standing_review: { student_id: string; registration_number: string; previous_status: string; target_status: string; reason: string } | null;
  graduation_review: { student_id: string; registration_number: string; credential: string; award_date: string; earned_credits: string; minimum_credits: string } | null;
  placement_review: { student_id: string; registration_number: string; source_name: string | null; target_name: string; readmission_id: string | null; reason: string } | null;
  actions: DecisionAction[];
  history: { actor_id: string; role: string; action: DecisionAction; reason: string; stage: number; occurred_at: string }[];
}
export interface Application {
  id: string;
  institution_id: string;
  institution_name: string;
  applicant_name: string;
  email: string;
  intake: string;
  status: string;
  version: number;
  approval_id: string | null;
  created_at: string;
}
export interface Student {
  id: string;
  institution_name: string;
  name: string;
  intake: string;
  registration_number: string;
  enrolled_at: string;
  initial_section_id: string | null;
  initial_section_name: string | null;
  current_section_id: string | null;
  current_section_name: string | null;
  academic_standing: string;
}
