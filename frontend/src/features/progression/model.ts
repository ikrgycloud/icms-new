import type { Named, Page } from '../../services/types';
import type { StudentChoice } from '../teaching/model';

export interface Policy {
  version: number;
  minimum_credits: string;
  credit_window: 'term' | 'cumulative';
  maximum_backlogs: number;
  minimum_result_percent: string | null;
  require_attendance: boolean;
  allow_exceptions: boolean;
}

export type Destination = Named & { active: boolean };
export type Exception = { student_id: string; reason: string };
export type Plan = { target_section_id: string; exceptions: Exception[] };
export type Summary = { eligible: number; held: number; exception: number };
export type Transition = 'semester' | 'year';

export interface Candidate extends StudentChoice {
  outcome: 'eligible' | 'held' | 'exception';
  credits: string;
  backlogs: string[];
  reasons: string[];
  exception_reason: string | null;
  placement?: 'held' | 'pending' | 'at_destination' | 'moved_on' | 'reversed';
}

export type Preview = Page<Candidate> & {
  destination_capacity: Capacity;
  policy: Policy; summary: Summary; preview_token: string; transition: Transition;
};

export type Capacity = { capacity: number | null; allocated: number; available: number | null; version: number };

export interface Rollover {
  id: string;
  source_section_id: string;
  target_section_id: string;
  source_name: string;
  target_name: string;
  transition: Transition;
  status: string;
  version: number;
  applied_at: string | null;
  submitted_at: string;
  summary: Summary;
  policy: Policy;
  reversal: { id: string; status: string; version: number; reason: string; applied_at: string | null } | null;
}

export type Report = Page<Candidate> & { rollover: Rollover };
export interface PlacementHistory {
  rollover_id: string | null;
  section_change_id: string | null;
  source_name: string;
  target_name: string;
  moved_at: string;
  reversed_at: string | null;
}
