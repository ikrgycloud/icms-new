import { randomBytes } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';

const credentialsPath = process.env.ICMS_BROWSER_CREDENTIALS;
if (!credentialsPath) throw new Error('Run scripts/test-browser.sh to prepare the browser fixture.');
const accounts: Record<string, string> = JSON.parse(readFileSync(credentialsPath, 'utf8'));

async function signIn(page: Page, username: string) {
  await page.goto('/');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(accounts[username]);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
}

async function navigate(page: Page, label: string) {
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: label, exact: true }).click();
}

async function confirm(page: Page, action: string) {
  await page.getByRole('button', { name: action, exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
}

test('the organization workspace reads and edits scoped records and verifies the audit ledger', async ({ page }) => {
  await signIn(page, 'aster-admin');
  await expect(page.getByRole('heading', { level: 2, name: 'Aster Education Group' })).toBeVisible();
  await expect(page.getByText('Aster Institute of Technology', { exact: true })).toBeVisible();
  if (process.env.ICMS_BROWSER_SCREENSHOT) {
    await page.screenshot({ path: process.env.ICMS_BROWSER_SCREENSHOT, animations: 'disabled', fullPage: true });
  }
  await navigate(page, 'Organization directory');
  await page.getByRole('button', { name: 'Campuses', exact: true }).click();
  await page.getByRole('button', { name: 'Add campus', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Campus name').fill('West Research Campus');
  await dialog.getByRole('combobox', { name: 'Institution', exact: true }).selectOption({ label: 'Aster Institute of Technology' });
  await dialog.getByLabel('City').fill('Bengaluru');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Search campuses' }).fill('West Research');
  await expect(page.getByRole('cell', { name: 'West Research Campus', exact: true })).toBeVisible();
  await navigate(page, 'Audit history');
  await page.getByRole('button', { name: 'Verify ledger' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'Ledger verified' })).toBeVisible();
  await page.getByRole('button', { name: 'Use dark theme' }).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: 'Open navigation' }).click();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
});

test('staff enroll an applicant, manage their ID card, and apply reviewed transfer and readmission placements', async ({ page, browser }) => {
  test.setTimeout(90_000);
  await signIn(page, 'aster-admissions');
  await navigate(page, 'Admissions');
  await page.getByRole('button', { name: 'New application' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Institution', exact: true }).selectOption({ label: 'Aster Institute of Technology' });
  await dialog.getByLabel('Applicant name').fill('Aarav Test Applicant');
  await dialog.getByLabel('Email').fill('aarav.test@example.com');
  await dialog.getByLabel('Intake').fill('2026–27');
  await dialog.getByRole('button', { name: 'Create draft' }).click();
  await expect(page.getByRole('heading', { name: 'Aarav Test Applicant' })).toBeVisible();
  const applicationUrl = page.url();
  await confirm(page, 'Submit for approval');
  await expect(page.getByText('In review', { exact: true })).toBeVisible();
  const approvalUrl = await page.getByRole('link', { name: 'Open approval record' }).getAttribute('href');
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to ICMS' })).toBeVisible();

  await signIn(page, 'aster-reviewer');
  await page.goto(approvalUrl!);
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await dialog.getByLabel('Reason for decision').fill('Applicant met the review criteria.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to ICMS' })).toBeVisible();

  await signIn(page, 'aster-admissions');
  await page.goto(applicationUrl);
  await confirm(page, 'Record offer');
  await confirm(page, 'Record acceptance');
  await page.getByRole('button', { name: 'Enrol student' }).click();
  await dialog.getByLabel('Registration number').fill('ASTER-E2E01');
  const placement = dialog.getByRole('combobox', { name: 'Initial section' });
  await expect(placement.locator('option').filter({ hasText: 'Section A' })).toHaveCount(1);
  await placement.selectOption({ index: 1 });
  await dialog.getByRole('button', { name: 'Confirm', exact: true }).click();
  await expect(page.getByText('Enrolled', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Find the student record' }).click();
  await expect(page.getByRole('cell', { name: 'ASTER-E2E01' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Section A' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'ID cards' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'aster-admin');
  await navigate(page, 'Student records');
  await page.getByRole('row').filter({ hasText: 'ASTER-E2E01' }).getByRole('link', { name: 'ID cards' }).click();
  await page.getByRole('button', { name: 'Issue ID card' }).click();
  const validThrough = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10);
  await dialog.getByLabel('Valid through').fill(validThrough);
  await dialog.getByRole('button', { name: 'Confirm issue' }).click();
  const card = page.getByRole('article', { name: 'Student ID card' });
  await expect(card.getByText('Aarav Test Applicant')).toBeVisible();
  const cardUrl = page.url();
  const cardNumber = (await card.getByTestId('student-card-number').textContent())!;
  await page.emulateMedia({ media: 'print' });
  await expect(card).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  await page.emulateMedia({ media: 'screen' });

  await navigate(page, 'Verify student ID');
  await page.getByLabel('Card number').fill(cardNumber);
  await page.getByRole('button', { name: 'Verify card', exact: true }).click();
  const verification = page.getByRole('region', { name: 'Verification result' });
  await expect(verification.getByText('Valid', { exact: true })).toBeVisible();
  await page.goto(cardUrl);
  await page.getByRole('button', { name: 'Revoke card', exact: true }).click();
  await dialog.getByLabel('Reason for revocation').fill('Lost student card');
  await dialog.getByRole('button', { name: 'Confirm revocation' }).click();
  await expect(page.getByRole('cell', { name: 'Revoked', exact: true })).toBeVisible();
  await navigate(page, 'Verify student ID');
  await page.getByLabel('Card number').fill(cardNumber);
  await page.getByRole('button', { name: 'Verify card', exact: true }).click();
  await expect(verification.getByText('Revoked', { exact: true })).toBeVisible();

  const session = await (await page.request.get('/api/v1/auth/session')).json();
  const api = `/api/v1/groups/${session.group_id}`;
  const enrolled = await (await page.request.get(`${api}/students?q=ASTER-E2E01`)).json();
  const sections = await (await page.request.get(`${api}/directory/section?q=Section%20A`)).json();
  const source = sections.items.find((section: { id: string }) => section.id === enrolled.items[0].current_section_id);
  const destination = await page.request.post(`${api}/directory/section`, {
    data: { parent_id: source.parent_id, name: 'Section Review Test' }, headers: { Origin: new URL(page.url()).origin },
  });
  expect(destination.status()).toBe(201);
  const target = await destination.json();
  await navigate(page, 'Student records');
  const student = page.getByRole('row').filter({ hasText: 'ASTER-E2E01' });
  await student.getByRole('link', { name: 'Manage placement' }).click();
  await page.getByRole('button', { name: 'Request section change' }).click();
  await dialog.getByRole('combobox', { name: 'Destination section' }).selectOption(target.id);
  await dialog.getByLabel('Reason for section change').fill('Approved cohort administration request.');
  await dialog.getByRole('button', { name: 'Send for review' }).click();
  const placementReview = page.getByRole('link', { name: 'Open section review' });
  await expect(placementReview).toBeVisible();
  const placementUrl = page.url();
  const placementReviewUrl = (await placementReview.getAttribute('href'))!;

  const reviewerContext = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    const reviewer = await reviewerContext.newPage();
    await signIn(reviewer, 'aster-rollover-reviewer');
    async function approve(url: string, action: string, reason: string) {
      await reviewer.goto(url);
      await reviewer.getByRole('button', { name: action, exact: true }).click();
      const reviewDialog = reviewer.getByRole('dialog');
      await reviewDialog.getByLabel('Reason for decision').fill(reason);
      await reviewDialog.getByRole('button', { name: 'Record decision' }).click();
      await expect(reviewer.getByText('Approved', { exact: true })).toBeVisible();
    }

    await approve(placementReviewUrl, 'Approve section change', 'Confirmed the target section and available capacity.');
    await page.goto(placementUrl);
    await page.getByRole('button', { name: 'Apply section change' }).click();
    await dialog.getByRole('button', { name: 'Confirm section change' }).click();
    await expect(page.getByRole('cell', { name: 'Applied', exact: true })).toBeVisible();
    await navigate(page, 'Student records');
    await expect(student.getByRole('cell', { name: 'Section Review Test', exact: true })).toBeVisible();

    await student.getByRole('link', { name: 'View standing' }).click();
    const standingUrl = page.url();
    async function applyStandingChange(action: string, reason: string) {
      await page.getByRole('button', { name: 'Request standing change' }).click();
      await dialog.getByRole('combobox', { name: 'Standing action' }).selectOption({ label: action });
      await dialog.getByLabel('Reason for change').fill(reason);
      await dialog.getByRole('button', { name: 'Send for review' }).click();
      const change = page.getByRole('row').filter({ hasText: reason });
      const link = change.getByRole('link', { name: 'Open standing review' });
      await expect(link).toBeVisible();
      const approval = (await link.getAttribute('href'))!;
      await approve(approval, 'Approve standing change', 'Confirmed the registrar eligibility evidence.');
      await page.goto(standingUrl);
      await change.getByRole('button', { name: 'Apply change' }).click();
      await dialog.getByRole('button', { name: 'Confirm standing change' }).click();
      await expect(change.getByRole('cell', { name: 'Applied', exact: true })).toBeVisible();
    }
    await applyStandingChange('Discontinue', 'Synthetic student interrupted the current period.');
    await applyStandingChange('Readmit', 'Approved academic return for the student.');
    await page.getByRole('link', { name: 'Manage placement' }).click();
    await page.getByRole('button', { name: 'Request readmission placement' }).click();
    const laterSection = dialog.getByRole('combobox', { name: 'Destination section' });
    const laterOption = laterSection.locator('option').filter({ hasText: /Section B · Semester 2/ });
    await expect(laterOption).toHaveCount(1);
    await laterSection.selectOption((await laterOption.getAttribute('value'))!);
    await dialog.getByLabel('Reason for section change').fill('Place readmitted student in the later semester.');
    await dialog.getByRole('button', { name: 'Send for review' }).click();
    const readmission = page.getByRole('row').filter({ hasText: 'Place readmitted student in the later semester.' });
    const readmissionReview = readmission.getByRole('link', { name: 'Open section review' });
    await expect(readmissionReview).toBeVisible();
    const readmissionReviewUrl = (await readmissionReview.getAttribute('href'))!;
    await reviewer.goto(readmissionReviewUrl);
    await expect(reviewer.getByText('Readmission placement', { exact: true })).toBeVisible();
    await approve(readmissionReviewUrl, 'Approve section change', 'Verified readmission approval and destination seat.');
    await page.goto(placementUrl);
    await readmission.getByRole('button', { name: 'Apply section change' }).click();
    await dialog.getByRole('button', { name: 'Confirm section change' }).click();
    await expect(readmission.getByRole('cell', { name: 'Applied', exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Request readmission placement' })).toHaveCount(0);
    await navigate(page, 'Student records');
    await expect(student.getByRole('cell', { name: 'Section B', exact: true })).toBeVisible();
  } finally {
    await reviewerContext.close();
  }
});

test('platform administration provisions a group', async ({ page }) => {
  await signIn(page, 'platform-admin');
  await expect(page.getByRole('heading', { level: 1, name: 'Platform administration' })).toBeVisible();
  await page.getByRole('button', { name: 'Provision group' }).click();
  await page.getByRole('dialog').getByLabel('Group name').fill('Harbor Education Network');
  await page.getByRole('dialog').getByRole('button', { name: 'Save group' }).click();
  await expect(page.getByRole('cell', { name: 'Harbor Education Network' })).toBeVisible();
});


test('a group administrator can assign a read-only role', async ({ page }) => {
  await signIn(page, 'aster-admin');
  await navigate(page, 'Users & roles');
  const dialog = page.getByRole('dialog');
  const password = randomBytes(24).toString('base64url');
  await page.getByRole('button', { name: 'Create account' }).click();
  await dialog.getByLabel('Username').fill('test-directory-reader');
  await dialog.getByLabel('Temporary password').fill(password);
  await dialog.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByRole('cell', { name: 'test-directory-reader' })).toBeVisible();
  await page.getByRole('button', { name: 'Roles', exact: true }).click();
  await page.getByRole('button', { name: 'Create role' }).click();
  await dialog.getByLabel('Role name').fill('Directory reader');
  await dialog.getByRole('checkbox', { name: 'View the organization directory' }).check();
  await dialog.getByRole('button', { name: 'Create role' }).click();
  await expect(page.getByRole('cell', { name: 'Directory reader', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Assignments', exact: true }).click();
  await page.getByRole('button', { name: 'Assign role' }).click();
  await dialog.getByRole('combobox', { name: 'Account', exact: true }).selectOption({ label: 'test-directory-reader' });
  await dialog.getByRole('combobox', { name: 'Role', exact: true }).selectOption({ label: 'Directory reader' });
  await dialog.getByRole('button', { name: 'Assign role' }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to ICMS' })).toBeVisible();
  await page.getByLabel('Username', { exact: true }).fill('test-directory-reader');
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await navigate(page, 'Organization directory');
  await expect(page.getByText('Aster Institute of Technology', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Add institution' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Users & roles' })).toHaveCount(0);
});


test('academic staff can maintain the course catalog and teaching periods', async ({ page }) => {
  await signIn(page, 'aster-admin');
  await navigate(page, 'Academic structure');
  await expect(page.getByText('2026 Academic Regulations').first()).toBeVisible();
  await page.getByRole('button', { name: 'Courses', exact: true }).click();
  await page.getByRole('button', { name: 'Add course' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Course name').fill('Enterprise Data Modelling');
  const program = dialog.getByRole('combobox', { name: 'Program', exact: true });
  const option = program.locator('option').filter({ hasText: /^BCA .* Aster Institute of Technology$/ });
  await expect(option).toHaveCount(1);
  await program.selectOption(await option.getAttribute('value') ?? '');
  await dialog.getByLabel('Course code').fill('db301');
  await dialog.getByLabel('Credits').fill('3.75');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole('textbox', { name: 'Search courses' }).fill('DB301');
  const course = page.getByRole('row').filter({ hasText: 'Enterprise Data Modelling' });
  await expect(course.getByRole('cell', { name: '3.75', exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Academic years', exact: true }).click();
  await page.getByRole('button', { name: 'Add academic year' }).click();
  const regulation = dialog.getByRole('combobox', { name: 'Regulation', exact: true });
  const regulationOption = regulation.locator('option').filter({ hasText: /^2026 Academic Regulations .* Aster Institute of Technology$/ });
  await expect(regulationOption).toHaveCount(1);
  await regulation.selectOption(await regulationOption.getAttribute('value') ?? '');
  await dialog.getByLabel('Academic year name').fill('2027–28 teaching year');
  await dialog.getByLabel('Start date').fill('2027-07-01');
  await dialog.getByLabel('End date').fill('2028-06-30');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);

  await page.getByRole('button', { name: 'Semesters', exact: true }).click();
  await page.getByRole('button', { name: 'Add semester' }).click();
  const year = dialog.getByRole('combobox', { name: 'Academic year', exact: true });
  const yearOption = year.locator('option').filter({ hasText: /^2027–28 teaching year/ });
  await expect(yearOption).toHaveCount(1);
  await year.selectOption(await yearOption.getAttribute('value') ?? '');
  await dialog.getByLabel('Semester name').fill('Autumn teaching term');
  await dialog.getByLabel('Start date').fill('2027-06-29');
  await dialog.getByLabel('End date').fill('2027-12-18');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog.getByRole('alert')).toContainText('Semester dates must fall within the academic year');
  await dialog.getByLabel('Start date').fill('2027-07-01');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);
  const yearFilter = page.getByRole('combobox', { name: 'Academic year', exact: true });
  const filterOption = yearFilter.locator('option').filter({ hasText: /^2027–28 teaching year/ });
  await yearFilter.selectOption(await filterOption.getAttribute('value') ?? '');
  await expect(page.getByRole('cell', { name: 'Autumn teaching term', exact: true })).toBeVisible();

});

test('academic staff deliver a course and independently review an attendance correction', async ({ page }) => {
  test.setTimeout(60_000);
  await signIn(page, 'aster-admin');
  await navigate(page, 'Course delivery');
  const regulation = page.getByRole('combobox', { name: 'Academic regulation' });
  const regulationOption = regulation.locator('option').filter({ hasText: /2026 Academic Regulations .* Aster Institute of Technology$/ });
  await expect(regulationOption).toHaveCount(1);
  await regulation.selectOption(await regulationOption.getAttribute('value') ?? '');

  const dialog = page.getByRole('dialog');
  await page.getByRole('button', { name: 'Publish curriculum' }).click();
  await dialog.getByLabel('Curriculum title').fill('BCA teaching plan');
  await dialog.getByRole('checkbox', { name: /CS101.*Programming Foundations.*credits/ }).check();
  await dialog.getByRole('button', { name: 'Publish version' }).click();
  await expect(page.getByRole('cell', { name: 'BCA teaching plan' })).toBeVisible();
  await expect(page.getByRole('cell', { name: 'Version 1' })).toBeVisible();

  await page.getByRole('button', { name: 'Offerings and registration' }).click();
  const section = page.getByRole('combobox', { name: 'Academic section' });
  const sectionOption = section.locator('option').filter({ hasText: /Section A .* Aster Institute of Technology$/ });
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Create offering' }).click();
  await dialog.getByRole('combobox', { name: 'Curriculum version' }).selectOption({ label: 'BCA teaching plan · Version 1' });
  await dialog.getByRole('combobox', { name: 'Course', exact: true }).selectOption({ label: 'CS101 · Programming Foundations' });
  await dialog.getByLabel('Capacity').fill('1');
  await dialog.getByRole('button', { name: 'Create offering' }).click();
  await page.getByRole('button', { name: 'Roster' }).click();
  await page.getByRole('button', { name: 'Register student' }).click();
  await dialog.getByRole('combobox', { name: 'Student', exact: true }).selectOption({ label: 'ASTER-26001 · Aanya Rao' });
  await dialog.getByRole('button', { name: 'Register student' }).click();
  await expect(page.getByText('1 of 1 seats filled')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Register student' })).toBeDisabled();
  await page.getByRole('button', { name: 'Withdraw', exact: true }).click();
  await dialog.getByRole('button', { name: 'Withdraw student' }).click();
  await expect(page.getByRole('cell', { name: 'Withdrawn' })).toBeVisible();
  await expect(page.getByText('0 of 1 seats filled')).toBeVisible();

  await page.getByRole('button', { name: 'Register student' }).click();
  await dialog.getByRole('combobox', { name: 'Student', exact: true }).selectOption({ label: 'ASTER-26001 · Aanya Rao' });
  await dialog.getByRole('button', { name: 'Register student' }).click();
  await expect(dialog).toHaveCount(0);

  await navigate(page, 'Organization directory');
  await page.getByRole('button', { name: 'Rooms', exact: true }).click();
  await page.getByRole('button', { name: 'Add room' }).click();
  await dialog.getByRole('combobox', { name: 'Campus', exact: true }).selectOption({ label: 'Bengaluru Main Campus' });
  await dialog.getByLabel('Room name').fill('Seminar Room 1');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);

  await navigate(page, 'Timetable & attendance');
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Schedule session' }).click();
  await dialog.getByRole('combobox', { name: 'Course offering' }).selectOption({ label: 'CS101 · Programming Foundations' });
  await dialog.getByRole('combobox', { name: 'Room', exact: true }).selectOption({ label: 'Seminar Room 1' });
  await dialog.getByLabel('Session date').fill('2026-11-05');
  await dialog.getByLabel('Start time (campus local)').fill('09:00');
  await dialog.getByLabel('End time (campus local)').fill('10:30');
  await dialog.getByRole('button', { name: 'Schedule session' }).click();
  const scheduled = page.getByRole('row').filter({ hasText: 'Seminar Room 1' });
  await expect(scheduled.getByRole('cell', { name: '09:00–10:30' })).toBeVisible();
  await scheduled.getByRole('button', { name: 'Attendance', exact: true }).click();
  const mark = page.getByRole('combobox', { name: /Mark for Aanya Rao/ });
  await page.getByRole('button', { name: 'Mark all present' }).click();
  await expect(mark).toHaveValue('present');
  await mark.selectOption('late');
  await page.getByRole('button', { name: 'Save draft', exact: true }).click();
  await expect(scheduled.getByRole('cell', { name: 'Draft', exact: true })).toBeVisible();
  await expect(mark).toHaveValue('late');
  await page.getByRole('button', { name: 'Finalize attendance', exact: true }).click();
  await dialog.getByRole('button', { name: 'Finalize', exact: true }).click();
  await expect(scheduled.getByRole('cell', { name: 'Finalized', exact: true })).toBeVisible();
  await expect(mark).toHaveCount(0);
  await page.getByRole('button', { name: 'Show course totals' }).click();
  const totals = page.getByRole('table').filter({ has: page.getByRole('columnheader', { name: 'Excused' }) });
  await expect(totals.getByRole('row').filter({ hasText: 'Aanya Rao' }).getByRole('cell').nth(3)).toHaveText('1');

  await page.getByRole('button', { name: 'Request correction' }).click();
  await dialog.getByRole('combobox', { name: 'Corrected mark' }).selectOption('excused');
  await dialog.getByLabel('Reason for correction').fill('Attendance staff confirmed an approved leave.');
  await dialog.getByRole('button', { name: 'Submit for approval' }).click();
  await expect(dialog).toHaveCount(0);
  await page.getByRole('button', { name: 'Show corrections' }).click();
  await expect(page.getByRole('cell', { name: 'Pending', exact: true })).toBeVisible();
  const approvalLink = page.getByRole('link', { name: 'Open request' });
  await expect(approvalLink).toBeVisible();
  const approvalUrl = await approvalLink.getAttribute('href');

  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to ICMS' })).toBeVisible();
  await signIn(page, 'aster-attendance-reviewer');
  await page.goto(approvalUrl!);
  await expect(page.getByText('Late → Excused', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Approve', exact: true }).click();
  await dialog.getByLabel('Reason for decision').fill('Reviewed the approved leave record.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to ICMS' })).toBeVisible();
  await signIn(page, 'aster-admin');
  await navigate(page, 'Timetable & attendance');
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await scheduled.getByRole('button', { name: 'Attendance', exact: true }).click();
  await page.getByRole('button', { name: 'Show course totals' }).click();
  await expect(totals.getByRole('row').filter({ hasText: 'Aanya Rao' }).getByRole('cell').nth(5)).toHaveText('1');

  await navigate(page, 'Course delivery');
  await page.getByRole('button', { name: 'Offerings and registration' }).click();
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Attendance eligibility', exact: true }).click();
  await expect(page.getByText('No attendance policy configured')).toBeVisible();
  await page.getByRole('button', { name: 'Configure attendance policy' }).click();
  await dialog.getByLabel('Minimum attendance percentage').fill('75');
  await dialog.getByRole('checkbox', { name: 'Excused marks count toward the total' }).check();
  await dialog.getByRole('button', { name: 'Save policy' }).click();
  await expect(page.getByText('Minimum attendance 75.00%')).toBeVisible();
  await page.getByRole('checkbox', { name: 'Show shortages only' }).check();
  const shortage = page.getByRole('row').filter({ hasText: 'Aanya Rao' });
  await expect(shortage.getByRole('cell', { name: '0.00%', exact: true })).toBeVisible();
  await expect(shortage.getByRole('cell', { name: 'Shortage', exact: true })).toBeVisible();
});

test('published credits support academic history, rollover, graduation and alumni conversion', async ({ page }) => {
  test.setTimeout(120_000);
  await signIn(page, 'cedar-admin');
  await navigate(page, 'Course delivery');
  const regulation = page.getByRole('combobox', { name: 'Academic regulation' });
  const regulationOption = regulation.locator('option').filter({ hasText: /2026 Academic Regulations .* Cedar College of Engineering$/ });
  await expect(regulationOption).toHaveCount(1);
  await regulation.selectOption(await regulationOption.getAttribute('value') ?? '');
  const dialog = page.getByRole('dialog');
  await page.getByRole('button', { name: 'Publish curriculum' }).click();
  await dialog.getByLabel('Curriculum title').fill('Cedar assessment curriculum');
  await dialog.getByRole('checkbox', { name: /CS101.*Programming Foundations.*credits/ }).check();
  await dialog.getByRole('button', { name: 'Publish version' }).click();
  await expect(dialog).toHaveCount(0);

  await page.getByRole('button', { name: 'Offerings and registration' }).click();
  const section = page.getByRole('combobox', { name: 'Academic section' });
  const sectionOption = section.locator('option').filter({ hasText: /Section A .* Cedar College of Engineering$/ });
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Create offering' }).click();
  await dialog.getByRole('combobox', { name: 'Curriculum version' }).selectOption({ label: 'Cedar assessment curriculum · Version 1' });
  await dialog.getByRole('combobox', { name: 'Course', exact: true }).selectOption({ label: 'CS101 · Programming Foundations' });
  await dialog.getByRole('button', { name: 'Create offering' }).click();
  await page.getByRole('button', { name: 'Roster', exact: true }).click();
  await page.getByRole('button', { name: 'Register student' }).click();
  await dialog.getByRole('combobox', { name: 'Student', exact: true }).selectOption({ label: 'CEDAR-26001 · Aanya Rao' });
  await dialog.getByRole('button', { name: 'Register student' }).click();
  await expect(page.getByText('1 of 30 seats filled')).toBeVisible();

  await page.getByRole('button', { name: 'Assessments', exact: true }).click();
  await page.getByRole('button', { name: 'New assessment' }).click();
  await dialog.getByLabel('Assessment title').fill('Programming midterm');
  await dialog.getByLabel('Assessment date').fill('2026-11-10');
  await dialog.getByLabel('Maximum points').fill('80');
  await dialog.getByLabel('Grade 1 label').fill('Needs improvement');
  await dialog.getByRole('button', { name: 'Add grade band' }).click();
  await dialog.getByLabel('Grade 2 label').fill('Distinction');
  await dialog.getByLabel('Grade 2 minimum percentage').fill('75');
  await dialog.getByRole('checkbox', { name: 'Grade 2 counts as passing' }).check();
  await dialog.getByRole('button', { name: 'Create assessment' }).click();
  await page.getByRole('link', { name: 'Programming midterm' }).click();
  const assessmentUrl = page.url();
  await expect(page.getByRole('button', { name: 'Submit results' })).toBeDisabled();
  await page.getByRole('button', { name: 'Enter marks' }).click();
  await dialog.getByRole('combobox', { name: 'Mark status for CEDAR-26001' }).selectOption('scored');
  await dialog.getByLabel('Points for CEDAR-26001').fill('60');
  await dialog.getByRole('button', { name: 'Save marks' }).click();
  await expect(page.getByRole('cell', { name: 'Distinction', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Submit results' }).click();
  await dialog.getByRole('button', { name: 'Submit for review' }).click();
  const review = page.getByRole('link', { name: 'Open result review' });
  await expect(review).toBeVisible();
  const reviewUrl = (await review.getAttribute('href'))!;
  await expect(page.getByRole('button', { name: 'Publish results' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-results-reader');
  await page.goto(assessmentUrl);
  await expect(page.getByRole('alert').filter({ hasText: 'Assessment not found' })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-marks-verifier');
  await page.goto(reviewUrl);
  await page.getByRole('link', { name: 'View assessment' }).click();
  await expect(page.getByRole('cell', { name: '60.00', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Enter marks' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Open result review' }).click();
  await page.getByRole('button', { name: 'Verify marks' }).click();
  await dialog.getByLabel('Reason for decision').fill('Checked entries against the graded scripts.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Approve results' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-results-approver');
  await page.goto(reviewUrl);
  await page.getByRole('button', { name: 'Approve results' }).click();
  await dialog.getByLabel('Reason for decision').fill('Approved the verified results for publication.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await page.goto(assessmentUrl);
  await page.getByRole('button', { name: 'Publish results' }).click();
  await dialog.getByRole('button', { name: 'Confirm publication' }).click();
  await expect(page.getByRole('heading', { name: 'Published results' })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-results-reader');
  await page.goto(assessmentUrl);
  const result = page.getByRole('row').filter({ hasText: 'CEDAR-26001' });
  await expect(result.getByRole('cell', { name: '75.00%', exact: true })).toBeVisible();
  await expect(result.getByRole('cell', { name: 'Distinction', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Enter marks' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await navigate(page, 'Course delivery');
  await page.getByRole('button', { name: 'Offerings and registration' }).click();
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Course results', exact: true }).click();
  await page.getByRole('button', { name: 'Prepare course results' }).click();
  await dialog.getByRole('combobox', { name: 'Published assessment' }).selectOption({ label: 'Programming midterm' });
  await dialog.getByRole('button', { name: 'Add component' }).click();
  await expect(dialog.getByLabel('Weight for Programming midterm')).toHaveValue('100');
  await dialog.getByLabel('Minimum passing percentage').fill('70');
  await dialog.getByRole('button', { name: 'Preview results' }).click();
  await expect(page.getByRole('columnheader', { name: 'Proposed credits' })).toBeVisible();
  await expect(page.getByRole('row').filter({ hasText: 'CEDAR-26001' }).getByRole('cell', { name: '4.00', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Submit course results' }).click();
  await dialog.getByRole('button', { name: 'Send to reviewer' }).click();
  const courseReview = page.getByRole('link', { name: 'Open course review' });
  await expect(courseReview).toBeVisible();
  const courseUrl = page.url();
  const courseReviewUrl = (await courseReview.getAttribute('href'))!;

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-results-approver');
  await page.goto(courseReviewUrl);
  await page.getByRole('link', { name: 'View course results' }).click();
  await expect(page.getByRole('cell', { name: '75.00%', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Open course review' }).click();
  await page.getByRole('button', { name: 'Approve course results' }).click();
  await dialog.getByLabel('Reason for decision').fill('Reviewed the component weights and credit award.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await page.goto(courseUrl);
  await page.getByRole('button', { name: 'Publish course results' }).click();
  await dialog.getByRole('button', { name: 'Award credits and publish' }).click();
  await expect(page.getByRole('columnheader', { name: 'Earned credits' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-results-reader');
  await page.goto(courseUrl);
  await expect(page.getByRole('heading', { name: 'Published course results' })).toBeVisible();
  await expect(page.getByRole('row').filter({ hasText: 'CEDAR-26001' }).getByRole('cell', { name: '4.00', exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await navigate(page, 'Academic structure');
  await page.getByRole('button', { name: 'Courses', exact: true }).click();
  await page.getByRole('button', { name: 'Add course' }).click();
  await dialog.getByLabel('Course name').fill('Programming and Design');
  const courseProgram = dialog.getByRole('combobox', { name: 'Program', exact: true });
  const cedarProgram = courseProgram.locator('option').filter({ hasText: /^BCA .* Cedar College of Engineering$/ });
  await expect(cedarProgram).toHaveCount(1);
  await courseProgram.selectOption(await cedarProgram.getAttribute('value') ?? '');
  await dialog.getByLabel('Course code').fill('CS110');
  await dialog.getByLabel('Credits').fill('4');
  await dialog.getByRole('button', { name: 'Add record' }).click();
  await expect(dialog).toHaveCount(0);

  await navigate(page, 'Course delivery');
  await expect(regulationOption).toHaveCount(1);
  await regulation.selectOption(await regulationOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Publish curriculum' }).click();
  await dialog.getByLabel('Curriculum title').fill('Cedar curriculum with equivalencies');
  await dialog.getByRole('button', { name: 'Remove CS101 · Programming Foundations', exact: true }).click();
  await dialog.getByRole('checkbox', { name: /CS110.*Programming and Design.*credits/ }).check();
  await dialog.getByRole('checkbox', { name: /MA101.*Applied Mathematics.*credits/ }).check();
  await dialog.getByRole('combobox', { name: 'Course needing a prerequisite' }).selectOption({ label: 'MA101 · Applied Mathematics' });
  await dialog.getByRole('combobox', { name: 'Prerequisite course' }).selectOption({ label: 'CS110 · Programming and Design' });
  await dialog.getByRole('button', { name: 'Add prerequisite' }).click();
  await dialog.getByRole('checkbox', { name: 'Required CS110 · Programming and Design', exact: true }).uncheck();
  await dialog.getByRole('checkbox', { name: 'Required MA101 · Applied Mathematics', exact: true }).uncheck();
  await dialog.getByRole('button', { name: 'Add elective basket' }).click();
  await dialog.getByLabel('Basket name').fill('Computing electives');
  await dialog.getByRole('checkbox', { name: 'Include CS110 · Programming and Design', exact: true }).check();
  await dialog.getByRole('checkbox', { name: 'Include MA101 · Applied Mathematics', exact: true }).check();
  await dialog.getByRole('button', { name: 'Choose an equivalent course' }).click();
  await dialog.getByRole('combobox', { name: 'Course fulfilled by equivalency' }).selectOption({ label: 'CS110 · Programming and Design' });
  await dialog.getByRole('combobox', { name: 'Prior course', exact: true }).selectOption({ label: 'CS101 · Programming Foundations · BCA' });
  await dialog.getByRole('button', { name: 'Add equivalency' }).click();
  await dialog.getByRole('button', { name: 'Publish version' }).click();
  const revisedCurriculum = page.getByRole('row').filter({ hasText: 'Cedar curriculum with equivalencies' });
  await revisedCurriculum.locator('summary').click();
  await expect(revisedCurriculum.getByText('Requires CS110')).toBeVisible();
  await expect(revisedCurriculum.getByText('Equivalent course CS101 · Programming Foundations · BCA')).toBeVisible();
  await expect(revisedCurriculum.getByText('Computing electives', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Offerings and registration' }).click();
  await expect(sectionOption).toHaveCount(1);
  await section.selectOption(await sectionOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Create offering' }).click();
  await dialog.getByRole('combobox', { name: 'Curriculum version' }).selectOption({ label: 'Cedar curriculum with equivalencies · Version 2' });
  await dialog.getByRole('combobox', { name: 'Course', exact: true }).selectOption({ label: 'MA101 · Applied Mathematics' });
  await dialog.getByRole('button', { name: 'Create offering' }).click();
  await page.getByRole('row').filter({ hasText: 'MA101' }).getByRole('button', { name: 'Roster', exact: true }).click();
  await page.getByRole('button', { name: 'Register student' }).click();
  await expect(dialog.getByText('Published passes required in CS110.')).toBeVisible();
  await expect(dialog.getByText('CS101 satisfies CS110')).toBeVisible();
  await expect(dialog.getByText('Computing electives · Maximum 1 per student in this section')).toBeVisible();
  await dialog.getByRole('combobox', { name: 'Student', exact: true }).selectOption({ label: 'CEDAR-26001 · Aanya Rao' });
  await dialog.getByRole('button', { name: 'Cancel' }).click();

  await navigate(page, 'Academic progression');
  const source = page.getByRole('combobox', { name: 'Source section' });
  const sourceOption = source.locator('option').filter({ hasText: /Section A .* Cedar College of Engineering$/ });
  await expect(sourceOption).toHaveCount(1);
  await source.selectOption(await sourceOption.getAttribute('value') ?? '');
  await page.getByRole('button', { name: 'Set capacity' }).click();
  await dialog.getByLabel('Maximum assigned students').fill('2');
  await dialog.getByRole('button', { name: 'Save capacity' }).click();
  await expect(page.getByText('1 assigned · 2 seats · 1 available')).toBeVisible();
  await page.getByRole('button', { name: 'Configure policy' }).click();
  await dialog.getByLabel('Minimum earned credits').fill('4');
  await dialog.getByLabel('Minimum published result percentage').fill('70');
  await dialog.getByRole('button', { name: 'Save policy' }).click();
  await page.getByRole('button', { name: 'Preview rollover' }).click();
  await dialog.getByRole('combobox', { name: 'Destination section' }).selectOption({ label: 'Section B · Semester 2 · 2026–27 · Cedar College of Engineering' });
  await dialog.getByRole('button', { name: 'Calculate eligibility' }).click();
  await expect(page.getByText('Eligible 1', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Submit rollover' }).click();
  await dialog.getByRole('button', { name: 'Send to reviewer' }).click();
  const rolloverReview = page.getByRole('link', { name: 'Open rollover review' });
  await expect(rolloverReview).toBeVisible();
  const rolloverUrl = page.url();
  const rolloverReviewUrl = (await rolloverReview.getAttribute('href'))!;
  await expect(page.getByRole('button', { name: 'Apply rollover' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-rollover-reviewer');
  await page.goto(rolloverReviewUrl);
  await page.getByRole('button', { name: 'Approve rollover' }).click();
  await dialog.getByLabel('Reason for decision').fill('Checked the official credits and destination roster.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await page.goto(rolloverUrl);
  await page.getByRole('button', { name: 'Apply rollover' }).click();
  await dialog.getByRole('button', { name: 'Confirm movement' }).click();
  await expect(page.getByRole('cell', { name: 'At destination', exact: true })).toBeVisible();
  await navigate(page, 'Student records');
  const student = page.getByRole('row').filter({ hasText: 'CEDAR-26001' });
  await expect(student.getByRole('cell', { name: 'Section B', exact: true })).toBeVisible();
  await student.getByRole('link', { name: 'Placement history' }).click();
  await expect(page.getByRole('link', { name: /Section B · Semester 2/ })).toBeVisible();

  await page.goto(rolloverUrl);
  await page.getByRole('button', { name: 'Request reversal' }).click();
  await dialog.getByLabel('Reversal reason').fill('Restore the source cohort before the destination opens.');
  await dialog.getByRole('button', { name: 'Send reversal for review' }).click();
  const reversalReview = page.getByRole('link', { name: 'Open reversal review' });
  await expect(reversalReview).toBeVisible();
  const reversalReviewUrl = (await reversalReview.getAttribute('href'))!;
  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-rollover-reviewer');
  await page.goto(reversalReviewUrl);
  await page.getByRole('button', { name: 'Approve reversal' }).click();
  await dialog.getByLabel('Reason for decision').fill('Confirmed destination registration has not started.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await page.goto(rolloverUrl);
  await page.getByRole('button', { name: 'Apply reversal' }).click();
  await dialog.getByRole('button', { name: 'Confirm movement' }).click();
  await expect(page.getByRole('cell', { name: 'Reversed', exact: true })).toBeVisible();
  await navigate(page, 'Student records');
  await expect(student.getByRole('cell', { name: 'Section A', exact: true })).toBeVisible();

  await student.getByRole('link', { name: 'Academic history', exact: true }).click();
  const courses = page.getByRole('region', { name: 'Course history' });
  await expect(courses.getByRole('cell', { name: '75.00%', exact: true })).toBeVisible();
  await expect(courses.getByText('1 course record · 4.00 earned credits')).toBeVisible();
  await expect(page.getByRole('region', { name: 'Placement history' }).getByRole('link', { name: /Section B · Semester 2/ })).toBeVisible();
  await courses.getByRole('combobox', { name: 'Outcome' }).selectOption({ label: 'Fail' });
  await expect(courses.getByText('No matching course records')).toBeVisible();
  await courses.getByRole('combobox', { name: 'Outcome' }).selectOption({ label: 'Pass' });
  const exportResult = page.waitForEvent('download');
  await courses.getByRole('button', { name: 'Export CSV' }).click();
  const download = await exportResult;
  expect(download.suggestedFilename()).toBe('academic-history.csv');
  expect(readFileSync((await download.path())!, 'utf8')).toContain('passed,75.00,4.00');

  await page.getByRole('link', { name: 'Graduation', exact: true }).click();
  await page.getByRole('button', { name: 'Configure graduation policy' }).click();
  await dialog.getByRole('combobox', { name: 'Curriculum version' }).selectOption({ label: 'Cedar curriculum with equivalencies · Version 2' });
  await dialog.getByLabel('Qualification name').fill('Programming Foundations Diploma');
  await dialog.getByLabel('Minimum graduation credits').fill('4');
  await dialog.getByRole('button', { name: 'Save graduation policy' }).click();
  await expect(page.getByText('Eligible', { exact: true })).toBeVisible();
  await expect(page.getByText('Computing electives · 1 of 1 published passes required', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Request graduation', exact: true }).click();
  await dialog.getByRole('button', { name: 'Send graduation for review' }).click();
  const graduationReview = page.getByRole('link', { name: 'Open graduation review' });
  await expect(graduationReview).toBeVisible();
  const graduationUrl = page.url();
  const graduationReviewUrl = (await graduationReview.getAttribute('href'))!;
  await expect(page.getByRole('button', { name: 'Award graduation' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-rollover-reviewer');
  await page.goto(graduationReviewUrl);
  await page.getByRole('link', { name: 'View graduation record' }).click();
  await page.locator('summary').filter({ hasText: 'Course evidence' }).click();
  await expect(page.getByText('CS110 · Programming and Design · 4.00 credits')).toBeVisible();
  await expect(page.getByText('Recognized from CS101')).toBeVisible();
  await page.getByRole('link', { name: 'Open graduation review' }).click();
  await page.getByRole('button', { name: 'Approve graduation', exact: true }).click();
  await dialog.getByLabel('Reason for decision').fill('Published results meet the diploma curriculum and credit rule.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'cedar-admin');
  await page.goto(graduationUrl);
  await page.getByRole('button', { name: 'Award graduation', exact: true }).click();
  await dialog.getByRole('button', { name: 'Confirm graduation award' }).click();
  await expect(page.getByRole('cell', { name: 'Awarded', exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Alumni record', exact: true }).click();
  await page.getByRole('button', { name: 'Convert to alumni' }).click();
  await dialog.getByRole('button', { name: 'Create alumni record' }).click();
  await page.getByRole('button', { name: 'Edit alumni details' }).click();
  await dialog.getByLabel('Employer').fill('Synthetic Research Lab');
  await dialog.getByLabel('Position').fill('Software engineer');
  await dialog.getByLabel('Contact email').fill('cedar-alumna@example.com');
  await dialog.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Synthetic Research Lab', { exact: true })).toBeVisible();
  await navigate(page, 'Alumni directory');
  await page.getByRole('textbox', { name: 'Search alumni' }).fill('Synthetic Research Lab');
  const alumnus = page.getByRole('row').filter({ hasText: 'CEDAR-26001' });
  await expect(alumnus.getByRole('cell', { name: 'Programming Foundations Diploma' })).toBeVisible();
  await alumnus.getByRole('link', { name: 'Aanya Rao' }).click();
  await page.getByRole('button', { name: 'Archive alumni record' }).click();
  await dialog.getByRole('button', { name: 'Confirm archive' }).click();
  await expect(page.getByText('Archived', { exact: true })).toBeVisible();
  await navigate(page, 'Alumni directory');
  await page.getByRole('combobox', { name: 'Directory status' }).selectOption({ label: 'Archived' });
  await expect(alumnus.getByRole('cell', { name: 'Archived', exact: true })).toBeVisible();
  await navigate(page, 'Student records');
  await expect(student.getByRole('cell', { name: 'Graduated', exact: true })).toBeVisible();
});

test('a registrar applies an independently reviewed suspension and the registry shows the new standing', async ({ page }) => {
  await signIn(page, 'aster-admin');
  await navigate(page, 'Student records');
  const student = page.getByRole('row').filter({ hasText: 'ASTER-26001' });
  await student.getByRole('link', { name: 'View standing' }).click();
  await page.getByRole('button', { name: 'Request standing change' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox', { name: 'Standing action' }).selectOption({ label: 'Suspend' });
  await dialog.getByLabel('Reason for change').fill('Registrar recorded the academic committee decision.');
  await dialog.getByRole('button', { name: 'Send for review' }).click();
  const review = page.getByRole('link', { name: 'Open standing review' });
  await expect(review).toBeVisible();
  const standingUrl = page.url();
  const reviewUrl = (await review.getAttribute('href'))!;
  await expect(page.getByRole('button', { name: 'Apply change' })).toHaveCount(0);

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'aster-rollover-reviewer');
  await page.goto(reviewUrl);
  await expect(page.getByText('Registrar recorded the academic committee decision.')).toBeVisible();
  await page.getByRole('button', { name: 'Approve standing change' }).click();
  await dialog.getByLabel('Reason for decision').fill('Verified the committee decision and the student record.');
  await dialog.getByRole('button', { name: 'Record decision' }).click();
  await expect(page.getByText('Approved', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Sign out' }).click();
  await signIn(page, 'aster-admin');
  await page.goto(standingUrl);
  await page.getByRole('button', { name: 'Apply change' }).click();
  await dialog.getByRole('button', { name: 'Confirm standing change' }).click();
  await expect(page.getByRole('row').filter({ hasText: 'Registrar recorded the academic committee decision.' })
    .getByRole('cell', { name: 'Applied', exact: true })).toBeVisible();
  await navigate(page, 'Student records');
  await page.getByRole('combobox', { name: 'Academic standing' }).selectOption({ label: 'Suspended' });
  await expect(student.getByRole('cell', { name: 'Suspended', exact: true })).toBeVisible();
});

test('authorized staff maintain a private student profile and its contact list', async ({ page }) => {
  await signIn(page, 'aster-admin');
  await navigate(page, 'Student records');
  await page.getByRole('row').filter({ hasText: 'ASTER-26001' }).getByRole('link', { name: 'View profile' }).click();
  const personal = page.getByRole('region', { name: 'Personal profile' });
  const dialog = page.getByRole('dialog');
  await personal.getByRole('button', { name: 'Edit profile' }).click();
  await dialog.getByLabel('Preferred name').fill('Test Student');
  await dialog.getByLabel('Date of birth').fill('2006-04-08');
  await dialog.getByLabel('Phone', { exact: true }).fill('+1 202 555 0142');
  await dialog.getByRole('button', { name: 'Save changes' }).click();
  await expect(personal.getByText('Test Student', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Add guardian' }).click();
  await dialog.getByLabel('Full name').fill('Test Guardian');
  await dialog.getByLabel('Relationship').fill('Parent');
  await dialog.getByLabel('Email', { exact: true }).fill('guardian@example.com');
  await dialog.getByRole('checkbox', { name: 'Primary contact' }).check();
  await dialog.getByRole('button', { name: 'Save changes' }).click();
  const guardian = page.getByRole('row').filter({ hasText: 'Test Guardian' });
  await expect(guardian.getByText('Primary', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Add emergency contact' }).click();
  await dialog.getByLabel('Full name').fill('Emergency Contact');
  await dialog.getByLabel('Relationship').fill('Aunt');
  await dialog.getByRole('textbox', { name: /^Phone/ }).fill('+1 202 555 0138');
  await dialog.getByRole('button', { name: 'Save changes' }).click();
  const emergency = page.getByRole('row').filter({ hasText: 'Emergency Contact' });
  await expect(emergency.getByRole('cell', { name: '+1 202 555 0138' })).toBeVisible();
  await emergency.getByRole('button', { name: 'Edit', exact: true }).click();
  await dialog.getByRole('textbox', { name: /^Phone/ }).fill('+1 202 555 0194');
  await dialog.getByRole('button', { name: 'Save changes' }).click();
  await expect(emergency.getByRole('cell', { name: '+1 202 555 0194' })).toBeVisible();
  await emergency.getByRole('button', { name: 'Remove', exact: true }).click();
  await dialog.getByRole('button', { name: 'Remove contact' }).click();
  await expect(page.getByText('No emergency contacts recorded', { exact: true })).toBeVisible();

  await page.reload();
  await expect(personal.getByText('Test Student', { exact: true })).toBeVisible();
  await expect(guardian.getByRole('cell', { name: 'guardian@example.com' })).toBeVisible();
});
