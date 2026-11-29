import type { Page } from '../../services/types';
import type { StudentChoice } from '../teaching/model';

export interface CourseResultPolicy {
  components: { assessment_id: string; weight: string }[];
  pass_percent: string;
  absence_as_zero: boolean;
}

export interface CourseResultRow extends StudentChoice {
  percentage: string | null;
  outcome: 'passed' | 'failed' | 'incomplete';
  credits: string;
}

type Summary = { students: number; passed: number; failed: number; incomplete: number };
export type CourseResultPreview = Page<CourseResultRow> & { preview_token: string; summary: Summary };

export interface CourseResultBatch {
  id: string;
  offering_id: string;
  revision: number;
  status: string;
  published_at: string | null;
  approval_version: number;
  course_code: string;
  course_name: string;
  policy: CourseResultPolicy;
}

export type CourseResultReport = Page<CourseResultRow> & {
  batch: CourseResultBatch;
  summary: Summary;
  component_titles: Record<string, string>;
};
