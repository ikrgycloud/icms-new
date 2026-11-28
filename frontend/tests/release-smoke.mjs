import { createHmac } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { chromium, expect } from '@playwright/test';

const account = JSON.parse(await readFile(process.env.ICMS_SMOKE_ACCOUNT, 'utf8'));
const origin = 'https://app.icms.test:3453';

// Trust the ephemeral fixture leaf key for Chromium. The shell independently validates both chains.
const browser = await chromium.launch({
  executablePath: process.env.ICMS_CHROMIUM_PATH || undefined,
  args: [
    '--host-resolver-rules=MAP app.icms.test 127.0.0.1,MAP idp.icms.test 127.0.0.1',
    '--no-proxy-server',
    `--ignore-certificate-errors-spki-list=${process.env.ICMS_SMOKE_TLS_PIN}`,
  ],
});

try {
  const page = await browser.newPage();
  await page.goto(`${origin}/`);
  await page.getByRole('button', { name: /sign in with your institution/i }).click();
  await page.waitForURL('https://idp.icms.test:3553/**');
  const request = new URL(page.url());
  expect(request.searchParams.get('code_challenge_method')).toBe('S256');
  expect(request.searchParams.get('acr_values')).toBe('urn:icms:smoke:mfa');
  await page.locator('#username').fill('release-operator');
  await page.locator('#password').fill(account.password);
  await page.locator('#kc-login').click();
  await expect(page.locator('input[name=otp]')).toBeVisible();

  const period = Buffer.alloc(8);
  period.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const digest = createHmac('sha1', account.otp).update(period).digest();
  const offset = digest.at(-1) & 15;
  const otp = String((digest.readUInt32BE(offset) & 0x7fffffff) % 1000000).padStart(6, '0');

  const authenticated = page.waitForResponse(response =>
    response.url() === `${origin}/api/v1/auth/session` && response.status() === 200);
  await page.locator('input[name=otp]').fill(otp);
  await page.locator('#kc-login').click();
  const { username, platform } = await (await authenticated).json();
  expect({ username, platform }).toEqual({ username: 'platform-admin', platform: true });
  await expect(page.getByRole('heading', { name: 'Platform administration' })).toBeVisible();
  await page.getByRole('button', { name: 'Provision group' }).click();
  await page.getByRole('dialog').getByLabel('Group name').fill('Release verification group');
  await page.getByRole('dialog').getByRole('button', { name: 'Save group' }).click();
  await expect(page.getByRole('cell', { name: 'Release verification group' })).toBeVisible();
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('button', { name: /sign in with your institution/i })).toBeVisible();
  console.log('Release browser passed Keycloak authorization code with S256, OTP, subject mapping and sign-out.');
} finally {
  await browser.close();
}
