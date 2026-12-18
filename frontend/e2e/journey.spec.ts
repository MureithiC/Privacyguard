import { expect, test, type Page } from "@playwright/test";

// End-to-end: FIND → REVIEW → REQUEST REMOVAL → TRACK → VERIFY, starting from the anonymous Quick Check.
// Requires the API running with demo providers and DEV_MAILBOX=true, or the docker compose stack with E2E_MAILPIT_URL (see docs/10-hosting-and-deployment.md).

test.describe.configure({ mode: "serial" });

const email = `e2e+${Date.now()}@example.com`;
const password = "a long enough passphrase 42";

// Codes are read from the dev outbox (single-process dev API) or, when E2E_MAILPIT_URL is set
// (docker compose, where a separate worker sends mail over SMTP), from Mailpit's API.
async function latestCode(page: Page): Promise<string> {
  // Public demo (DEMO_SHOW_CODES): the code is shown on screen.
  const notice = page.getByText(/here is your code/);
  if (await notice.count()) return (await notice.first().innerText()).match(/(\d{6})/)![1];
  const mailpit = process.env.E2E_MAILPIT_URL;
  for (let attempt = 0; attempt < 20; attempt++) {
    let bodies: string[] = [];
    if (mailpit) {
      const list = await (await page.request.get(`${mailpit}/api/v1/search?query=${encodeURIComponent(`to:"${email}"`)}`)).json();
      for (const m of (list.messages ?? []).slice(0, 5)) {
        bodies.push((await (await page.request.get(`${mailpit}/api/v1/message/${m.ID}`)).json()).Text ?? "");
      }
    } else {
      const items = (await (await page.request.get("/api/v1/dev/outbox?limit=5")).json()).data as { to: string; body: string }[];
      bodies = items.filter((m) => m.to === email).map((m) => m.body);
    }
    const hit = bodies.find((b) => /\b\d{6}\b/.test(b));
    if (hit) return hit.match(/\b(\d{6})\b/)![1];
    await page.waitForTimeout(500);
  }
  throw new Error("no verification email");
}

async function lastEmail(page: Page): Promise<{ to: string; replyTo: string | null }> {
  const mailpit = process.env.E2E_MAILPIT_URL;
  if (!mailpit) {
    const [m] = (await (await page.request.get("/api/v1/dev/outbox?limit=1")).json()).data;
    return { to: m.to, replyTo: m.reply_to };
  }
  const [m] = (await (await page.request.get(`${mailpit}/api/v1/messages?limit=1`)).json()).messages;
  return { to: m.To[0].Address, replyTo: m.ReplyTo?.[0]?.Address ?? null };
}

test("anonymous quick check shows aggregate results and asks to sign up to act", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Email address").fill("someone@example.com");
  await page.getByLabel("Full name").fill("Amina Otieno");
  await page.getByLabel("City (optional)").fill("Nairobi");
  await page.getByRole("button", { name: "Check my exposure" }).click();
  await expect(page.getByRole("heading", { name: "Your results" })).toBeVisible();
  await expect(page.getByText("Data breaches", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("People-search sites", { exact: true }).first()).toBeVisible();
  // Counts only: no URLs or site names are revealed anonymously.
  await expect(page.locator("text=peoplefinder-demo.example")).toHaveCount(0);
  await page.getByRole("link", { name: "Request removal" }).first().click();
  await expect(page).toHaveURL(/\/register\?next=%2Fapp%2Ffootprint|\/register\?next=\/app\/footprint/);
});

test("protected pages require sign-in", async ({ page }) => {
  await page.goto("/app/requests");
  await expect(page).toHaveURL(/\/login\?next=%2Fapp%2Frequests/);
});

test("full journey: register, verify, scan, request removal, approve, send, verify removal", async ({ page }) => {
  await page.goto("/register?next=/app/footprint");
  await page.getByLabel("Full name").fill("Amina Otieno");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByLabel("Country you live in").selectOption("KE");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();

  await expect(page.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await page.getByLabel("Verification code").fill(await latestCode(page));
  await page.getByRole("button", { name: "Verify email" }).click();

  // Back where they were heading: the footprint page.
  await expect(page).toHaveURL(/\/app\/footprint/);
  await expect(page.getByRole("heading", { name: "Digital Footprint" })).toBeVisible();
  await page.getByRole("button", { name: "Run a scan" }).first().click();
  await expect(page.getByText(/Scan completed: \d+ new/).first()).toBeVisible();
  await expect(page.getByText("Demo data").first()).toBeVisible();

  // Request removal from the data broker finding.
  const broker = page.locator("li.card", { hasText: "DataBroker Hub" }).first();
  await broker.getByRole("button", { name: "Request removal" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByText("Is this really about you?").first()).toBeVisible();
  await dialog.getByRole("button", { name: /Draft the request/ }).click();

  // Review → approve → send.
  await expect(page).toHaveURL(/\/app\/requests\/[0-9a-f-]+$/);
  await expect(page.getByText("Awaiting your approval").first()).toBeVisible();
  await expect(page.getByLabel("Message")).toHaveValue(/Kenya Data Protection Act|Data Protection Act, 2019/);
  await expect(page.getByRole("button", { name: "Send request now" })).toHaveCount(0); // can't send before approval
  await page.getByRole("button", { name: "Approve request" }).click();
  const approve = page.getByRole("dialog", { name: "Approve this request" });
  await expect(approve.getByRole("button", { name: "Approve" })).toBeDisabled();
  await approve.getByRole("checkbox").check();
  await approve.getByRole("button", { name: "Approve" }).click();
  await page.getByRole("button", { name: "Send request now" }).click();
  await expect(page.getByText("Request sent.").first()).toBeVisible();
  await expect(page.getByText("Sent", { exact: true }).first()).toBeVisible();

  // The request email went to the verified registry contact, with replies to the user.
  // (Skipped on the public demo image, which has no mailbox to inspect: E2E_PUBLIC_DEMO=1.)
  if (!process.env.E2E_PUBLIC_DEMO) {
    const sent = await lastEmail(page);
    expect(sent.to).toBe("dpo@databroker-demo.example");
    expect(sent.replyTo).toBe(email);
  }

  // Verify: page re-check (simulated for demo domains) confirms removal.
  await page.goto("/app/monitoring");
  await page.locator("section", { hasText: "Page re-check" }).getByRole("button", { name: "Run now" }).click();
  await expect(page.getByText(/Done: checked/).first()).toBeVisible();
  await page.goto("/app/requests");
  await expect(page.getByText("Removal verified").first()).toBeVisible();

  // Dashboard reflects progress.
  await page.goto("/app");
  await expect(page.getByText("Protection progress").first()).toBeVisible();
});

test("breach monitoring raises alerts with a remediation checklist", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/app$/);
  await page.goto("/app/breaches");
  await page.getByRole("button", { name: "Check now" }).click();
  await expect(page.getByText(/Checked 1 email/).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "DemoShop (demo)" })).toBeVisible();
  await page.goto("/app/alerts");
  await expect(page.getByText("Change your password on the affected service").first()).toBeVisible();
  await page.getByRole("button", { name: "Acknowledge" }).first().click();
});
