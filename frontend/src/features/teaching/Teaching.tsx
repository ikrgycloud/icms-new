import { useState } from 'react';
import { Button } from '@mui/material';
import { useWorkspace } from '../../app/workspace';
import { PageHeading } from '../../components/ui';
import { Curricula } from './Curricula';
import { FacultyDirectory } from './Faculty';
import { Offerings } from './Offerings';

export function Teaching() {
  const [tab, setTab] = useState<'curricula' | 'offerings' | 'faculty'>('curricula');
  const { access } = useWorkspace();
  const canBrowseFaculty = ['group', 'institution', 'campus', 'department'].includes(access?.scope_kind ?? '');
  return <>
    <PageHeading title="Course delivery" description="Publish curriculum versions, offer courses to sections, and manage student registration." />
    <section className="panel">
      <div className="tabs" aria-label="Course delivery views">
        <Button aria-pressed={tab === 'curricula'} onClick={() => setTab('curricula')}>Curricula</Button>
        <Button aria-pressed={tab === 'offerings'} onClick={() => setTab('offerings')}>Offerings and registration</Button>
        {canBrowseFaculty && <Button aria-pressed={tab === 'faculty'} onClick={() => setTab('faculty')}>Faculty directory</Button>}
      </div>
      {tab === 'curricula' && <Curricula />}
      {tab === 'offerings' && <Offerings />}
      {tab === 'faculty' && <FacultyDirectory />}
    </section>
  </>;
}
