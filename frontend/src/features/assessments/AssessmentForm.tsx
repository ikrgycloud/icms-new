import { useRef, useState } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import Add from '@mui/icons-material/Add';
import { useGroupWrite } from '../../app/workspace';
import { Field, FormDialog, formText } from '../../components/ui';
import type { Assessment, GradeBand } from './model';

const firstBand: GradeBand = { label: '', minimum_percent: '0', passing: false };

export function AssessmentForm({ offeringId, assessment, close }: {
  offeringId: string; assessment?: Assessment; close: () => void;
}) {
  const [bands, setBands] = useState(() => (assessment?.grade_bands ?? [firstBand]).map((band, id) => ({ ...band, id })));
  const nextId = useRef(bands.length);
  const write = useGroupWrite();
  return <FormDialog title={assessment ? 'Edit internal assessment' : 'New internal assessment'}
    submitLabel={assessment ? 'Save assessment' : 'Create assessment'} close={close}
    submit={(values) => write(
      assessment ? `/assessments/${assessment.id}` : `/assessments/offerings/${offeringId}`,
      assessment ? 'PATCH' : 'POST',
      {
        ...(assessment ? { version: assessment.version } : {}),
        title: formText(values, 'title'),
        assessment_date: formText(values, 'assessment_date'),
        max_points: formText(values, 'max_points'),
        grade_bands: bands.map(({ id }) => ({
          label: formText(values, `label-${id}`),
          minimum_percent: formText(values, `cutoff-${id}`),
          passing: values.has(`passing-${id}`),
        })),
      },
    )}>
    <Field name="title" label="Assessment title" defaultValue={assessment?.title} required
      slotProps={{ htmlInput: { maxLength: 160 } }} />
    <Field name="assessment_date" label="Assessment date" type="date" defaultValue={assessment?.assessment_date}
      required slotProps={{ inputLabel: { shrink: true } }} />
    <Field name="max_points" label="Maximum points" type="number" defaultValue={assessment?.max_points} required
      slotProps={{ htmlInput: { min: '0.01', max: '999999.99', step: '0.01' } }} />
    <fieldset className="stage-fields">
      <legend>Grade bands</legend>
      <p className="muted">Include a grade band at 0%. Each mark earns the highest band it meets.</p>
      {bands.map((band, index) => <div key={band.id} className="assessment-band">
        <Field name={`label-${band.id}`} label={`Grade ${index + 1} label`} defaultValue={band.label}
          required slotProps={{ htmlInput: { maxLength: 24 } }} />
        <Field name={`cutoff-${band.id}`} label={`Grade ${index + 1} minimum percentage`} type="number"
          defaultValue={band.minimum_percent} required slotProps={{ htmlInput: { min: 0, max: 100, step: '0.01' } }} />
        <FormControlLabel control={<Checkbox name={`passing-${band.id}`} defaultChecked={band.passing} />}
          label={`Grade ${index + 1} counts as passing`} />
        {bands.length > 1 && <Button size="small" onClick={() => setBands(bands.filter(({ id }) => id !== band.id))}
          aria-label={`Remove grade band ${index + 1}`}>Remove</Button>}
      </div>)}
      <Button startIcon={<Add />} size="small" disabled={bands.length >= 20} onClick={() => {
        const id = nextId.current++;
        setBands([...bands, { id, label: '', minimum_percent: '', passing: false }]);
      }}>Add grade band</Button>
    </fieldset>
  </FormDialog>;
}
