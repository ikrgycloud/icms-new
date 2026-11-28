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

test('an admissions officer and independent reviewer take an application through enrolment', async ({ page }) => {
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
