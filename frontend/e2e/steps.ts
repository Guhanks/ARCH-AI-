import { expect, type Page } from "@playwright/test";
import path from "node:path";

export const PASSWORD = "correct horse battery";
export const file = (name: string) => path.join(import.meta.dirname, "files", name);

export async function register(page: Page, name: string): Promise<string> {
  const email = `e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`;
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Name").fill(name);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "Projects" })).toBeVisible();
  return email;
}

export async function newProject(page: Page, name: string) {
  await page.getByRole("button", { name: "New project" }).first().click();
  await page.getByLabel("Project name").fill(name);
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByText("Drop drawings here")).toBeVisible();
}

export const open = (page: Page, screen: string) => page.getByRole("navigation", { name: "Project" }).getByText(screen, { exact: true }).click();

export async function readDrawing(page: Page, name: string) {
  await page.locator("#files").setInputFiles(file(name));
  await page.getByRole("button", { name: "Review drawings" }).click({ timeout: 90_000 });
  await page.getByRole("button", { name: "Confirm this drawing" }).click();
  await page.getByRole("button", { name: "Rebuild the plan" }).click();
  await expect(page.getByText("What was recognised")).toBeVisible();
}

export async function approveBuilding(page: Page, frontIsSouth = true) {
  await open(page, "Orientation");
  await page.getByRole("button", { name: "Confirm north" }).click();
  if (frontIsSouth) {
    const front = page.getByLabel("Main facade");
    const south = (await front.locator("option").allTextContents()).find((o) => o.endsWith("south"))!;
    await front.selectOption({ label: south });
  }
  await open(page, "Heights and site");
  await page.getByRole("button", { name: "Confirm these heights" }).click();
  await page.getByRole("button", { name: "Approve building" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Approve building" }).click();
  await page.getByRole("link", { name: "Design the exterior" }).click();
}

export async function approveDesign(page: Page, style: string) {
  await page.getByRole("button", { name: "Generate designs" }).first().click();
  for (const s of ["Contemporary", "Minimalist", "Tropical", "Traditional"]) await page.getByRole("dialog").getByLabel(s).setChecked(s === style);
  await page.getByRole("button", { name: "Generate 1 design" }).click();
  await expect(page.getByText("Passed the fit check")).toBeVisible();
  const approve = page.getByRole("button", { name: "Approve this design" });
  await expect(approve).toBeDisabled();
  for (const box of await page.locator("fieldset").filter({ hasText: "This design assumes" }).getByRole("checkbox").all()) await box.check();
  await approve.click();
  await page.getByRole("link", { name: "Go to the 3D model" }).click();
}

export async function buildModel(page: Page) {
  await page.getByRole("button", { name: /^Build "/ }).first().click();
  await expect(page.getByText("The finished model matches your drawing")).toBeVisible();
  await expect(page.locator("canvas")).toBeVisible();
}
