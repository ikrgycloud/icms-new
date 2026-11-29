import { useState } from 'react';
import { Button } from '@mui/material';
import { PageHeading } from '../../components/ui';
import { Curricula } from './Curricula';
import { Offerings } from './Offerings';

export function Teaching() {
  const [tab, setTab] = useState<'curricula' | 'offerings'>('curricula');
  return <>
    <PageHeading title="Course delivery" description="Publish curriculum versions, offer courses to sections, and manage student registration." />
    <section className="panel">
      <div className="tabs" aria-label="Course delivery views">
        <Button aria-pressed={tab === 'curricula'} onClick={() => setTab('curricula')}>Curricula</Button>
        <Button aria-pressed={tab === 'offerings'} onClick={() => setTab('offerings')}>Offerings and registration</Button>
      </div>
      {tab === 'curricula' ? <Curricula /> : <Offerings />}
    </section>
  </>;
}
