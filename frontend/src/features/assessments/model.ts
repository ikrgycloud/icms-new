import type { Page } from '../../services/types';
import type { StudentChoice } from '../teaching/model';

export interface GradeBand {
  label: string;
  minimum_percent: string;
  passing: boolean;
}

export interface Assessment {
  id: string;
  offering_id: string;
  title: string;
  assessment_date: string;
  max_points: string;
  grade_bands: GradeBand[];
  roster_frozen: boolean;
  status: 'draft' | 'in_review' | 'approved' | 'published';
  version: number;
  published_at: string | null;
}

export interface AssessmentDetail extends Assessment {
  course_code: string;
  course_name: string;
  active: boolean;
  review: { id: string; status: string; stage: number; current_stage: string; submitted_at: string } | null;
}

export type MarkStatus = 'unmarked' | 'scored' | 'absent';

export interface AssessmentMark extends StudentChoice {
  status: MarkStatus;
  points: string | null;
  percentage: string | null;
  grade: string | null;
  passing: boolean | null;
}

export interface MarksPage extends Page<AssessmentMark> {
  version: number;
  summary: { students: number; unmarked: number; absent: number; passed: number; failed: number };
}
