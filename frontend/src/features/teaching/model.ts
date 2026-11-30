import type { AttendanceMark, Named, RoomKind } from '../../services/types';

export type AcademicChoice = Named & { active: boolean };
export type CatalogCourse = Named & { code: string; credits: string };
export type CurriculumCourse = Omit<CatalogCourse, 'id'> & { course_id: string; required: boolean };
export interface Prerequisite {
  course_id: string;
  prerequisite_course_id: string;
  prerequisite_code: string;
  prerequisite_name: string;
}
export type ElectiveBasketSummary = Named & { minimum_passes: number; maximum_per_section: number };
export type ElectiveBasket = ElectiveBasketSummary & { course_ids: string[] };
export type EquivalencyCourse = CatalogCourse & { program: string; active: boolean };
export type Equivalency = {
  source_course_id: string; target_course_id: string; source_code: string; source_name: string; source_program: string;
};
export interface Curriculum {
  id: string;
  regulation_id: string;
  title: string;
  version: number;
  published_at: string;
  courses: CurriculumCourse[];
  prerequisites: Prerequisite[];
  elective_baskets: ElectiveBasket[];
  equivalencies: Equivalency[];
}
export interface Offering {
  id: string;
  section_id: string;
  curriculum_id: string;
  course: CurriculumCourse;
  capacity: number;
  registered_count: number;
  registration_open: boolean;
  version: number;
  prerequisites: Prerequisite[];
  elective_basket: ElectiveBasketSummary | null;
  equivalencies: Equivalency[];
}
export type StudentChoice = Named & { registration_number: string };
export type Registration = StudentChoice & { registered_at: string; withdrawn_at: string | null };

type SessionStatus = 'scheduled' | 'draft' | 'finalized' | 'cancelled';
export type SessionKind = 'lecture' | 'laboratory';
export type TeachingSpace = Named & { room_kind: RoomKind; room_capacity: number | null };
export interface TeachingSession {
  id: string;
  offering_id: string;
  course_code: string;
  course_name: string;
  room_id: string;
  room_name: string;
  room_kind: RoomKind;
  room_capacity: number | null;
  session_date: string;
  starts_at: string;
  ends_at: string;
  version: number;
  status: SessionStatus;
  session_kind: SessionKind;
  faculty: Named[];
}
const markLabels: Record<AttendanceMark, string> = { present: 'Present', late: 'Late', absent: 'Absent', excused: 'Excused' };
export const attendanceOptions = (Object.keys(markLabels) as AttendanceMark[]).map((id) => ({ id, name: markLabels[id] }));
export function markLabel(mark: AttendanceMark) {
  return markLabels[mark];
}
export type AttendanceStudent = StudentChoice & { mark: AttendanceMark | null };
export type AttendanceSheet = { version: number; status: SessionStatus; students: AttendanceStudent[] };
export type AttendanceSummaryRow = StudentChoice & Record<AttendanceMark, number>;
export interface AttendancePolicy {
  version: number;
  minimum_percent: string;
  late_as_present: boolean;
  excused_in_total: boolean;
}
export type EligibilityRow = AttendanceSummaryRow & { rate_percent: string | null; status: string };
