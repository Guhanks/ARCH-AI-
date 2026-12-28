import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { approveBuilding, approveDesign, buildModel, newProject, open, readDrawing, register } from "./steps";

test("from a drawing to a downloaded package", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await register(page, "Journey");
  await newProject(page, "Courtyard house");
  await readDrawing(page, "courtyard.dxf");
  await expect(page.getByText("10 walls, 4 doors, 7 windows, 2 rooms")).toBeVisible();
  await approveBuilding(page);
  await approveDesign(page, "Contemporary");
  await buildModel(page);

  await open(page, "Materials");
  await page.getByLabel("Colour of Off-white plaster").fill("#c9d6c3");
  await page.getByRole("button", { name: "Send 1 change" }).click();
  await expect(page.getByText("Change the colour of Off-white plaster to #C9D6C3.")).toBeVisible();
  await page.getByRole("button", { name: "Accept and build" }).click(); // its assumption was accepted before
  await expect(page.getByText("Touched parts on model 2")).toBeVisible();

  await page.getByLabel("What should change?").fill("Remove the sunshades. Add a swimming pool.");
  await page.getByRole("button", { name: "Prepare change" }).click();
  await expect(page.getByText("Not understood: Add a swimming pool")).toBeVisible();
  await page.getByRole("button", { name: "Discard" }).click();
  await expect(page.getByText("What was proposed")).toBeVisible();

  await open(page, "Renders");
  await page.getByRole("button", { name: "Render", exact: true }).click();
  await expect(page.getByText("Each image was compared with the model outline and its materials.")).toBeVisible({ timeout: 240_000 });
  await expect(page.getByRole("img", { name: /of the building$/ })).toHaveCount(2);

  await open(page, "Export");
  await page.getByLabel(/^Blender/).check();
  await page.getByRole("button", { name: "Release and pack" }).click();
  const waiting = page.waitForEvent("download", { timeout: 120_000 });
  await page.getByRole("button", { name: /^Download/ }).click({ timeout: 120_000 });
  const saved = await (await waiting).path();
  expect(readFileSync(saved).subarray(0, 2).toString()).toBe("PK");
  await page.getByText(/files, how each was checked/).click();
  await expect(page.getByText(/Read back: \d+ components, largest difference 0\.00 mm/)).toHaveCount(5);
  expect(errors).toEqual([]);
});
