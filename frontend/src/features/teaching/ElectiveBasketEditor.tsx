import { useId, useRef } from 'react';
import { Button, Checkbox, FormControlLabel } from '@mui/material';
import { Field } from '../../components/ui';
import type { ElectiveBasket } from './model';

export type BasketDraft = Omit<ElectiveBasket, 'minimum_passes' | 'maximum_per_section'> & {
  minimum_passes: string;
  maximum_per_section: string;
};

type Choice = { id: string; name: string };

export function ElectiveBasketEditor({ baskets, electives, save }: {
  baskets: BasketDraft[];
  electives: Choice[];
  save: (value: BasketDraft[]) => void;
}) {
  const draftPrefix = useId();
  const nextDraft = useRef(0);
  function update(id: string, changes: Partial<BasketDraft>) {
    save(baskets.map((item) => item.id === id ? { ...item, ...changes } : item));
  }

  return <fieldset className="teaching-selection">
    <legend>Elective baskets</legend>
    {baskets.map((basket, index) => {
      const assigned = new Set(baskets.filter((item) => item.id !== basket.id).flatMap((item) => item.course_ids));
      return <fieldset className="teaching-selection" key={basket.id}>
        <legend>{basket.name || `Elective basket ${index + 1}`}</legend>
        <Field label="Basket name" value={basket.name} required slotProps={{ htmlInput: { maxLength: 100 } }}
          onChange={(event) => update(basket.id, { name: event.target.value })} />
        <Field label="Minimum passes for graduation" value={basket.minimum_passes} required type="number"
          slotProps={{ htmlInput: { min: 1, max: 200, step: 1 } }}
          onChange={(event) => update(basket.id, { minimum_passes: event.target.value })} />
        <Field label="Maximum choices per section" value={basket.maximum_per_section} required type="number"
          slotProps={{ htmlInput: { min: 1, max: 200, step: 1 } }}
          onChange={(event) => update(basket.id, { maximum_per_section: event.target.value })} />
        {electives.filter((course) => !assigned.has(course.id)).map((course) => {
          const selected = basket.course_ids.includes(course.id);
          return <FormControlLabel key={course.id} label={`Include ${course.name}`} control={<Checkbox size="small"
            checked={selected} onChange={(_, checked) => update(basket.id, {
              course_ids: checked ? [...basket.course_ids, course.id] : basket.course_ids.filter((id) => id !== course.id),
            })} />} />;
        })}
        <Button size="small" onClick={() => save(baskets.filter((item) => item.id !== basket.id))}>Remove basket</Button>
      </fieldset>;
    })}
    <Button size="small" disabled={electives.length - baskets.reduce((count, basket) => count + basket.course_ids.length, 0) < 2}
      onClick={() => save([...baskets, { id: `${draftPrefix}-${nextDraft.current++}`, name: '', minimum_passes: '1', maximum_per_section: '1', course_ids: [] }])}>
      Add elective basket
    </Button>
  </fieldset>;
}
