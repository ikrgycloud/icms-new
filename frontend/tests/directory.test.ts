import { describe, expect, it } from 'vitest';
import { visibleDirectory } from '../src/features/directoryTypes';
import { params } from '../src/services/api';

describe('visible organization types', () => {
  it('shows only descendants or the current directory scope', () => {
    expect(visibleDirectory('group')).toEqual(['institution', 'campus', 'school', 'department', 'program', 'room']);
    expect(visibleDirectory('campus')).toEqual(['campus', 'school', 'department', 'program', 'room']);
    expect(visibleDirectory('department')).toEqual(['department', 'program']);
    expect(visibleDirectory('department', true)).toEqual(['regulation', 'academic-year', 'semester', 'section', 'course']);
  });
});

describe('request parameters', () => {
  it('preserves zeroes and encodes user-supplied filters', () => {
    expect(params({ offset: 0, descending: false, q: 'A & B', campus: null })).toBe('?offset=0&descending=false&q=A+%26+B');
  });
});
