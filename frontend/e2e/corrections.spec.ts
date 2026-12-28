import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { approveBuilding, approveDesign, buildModel, file, newProject, open, PASSWORD, readDrawing, register } from "./steps";

test("corrections by hand on a two-storey plan", async ({ page }) => {
  await register(page, "Corrections");
  await newProject(page, "Stepped villa");
  await page.locator("#files").setInputFiles({ name: "old.dwg", mimeType: "application/acad", buffer: Buffer.from("AC1032 not a dxf") });
  await expect(page.getByText(/DWG files cannot be read directly/)).toBeVisible();
  await readDrawing(page, "villa.dxf");
  await expect(page.getByText("6 walls, 3 doors, 5 windows, 3 rooms")).toBeVisible();

  // A window by clicking on the north wall, in the bay that has none.
  const plan = page.getByLabel("Ground floor, rebuilt plan");
  const kitchen = await page.getByText("KITCHEN", { exact: true }).boundingBox();
  const label = await page.getByText("LIVING", { exact: true }).boundingBox();
  const box = (await plan.boundingBox())!;
  await page.getByRole("button", { name: "Add opening" }).click();
  // The wall runs along the top of the plan; find it by probing upwards from the room name.
  const x = kitchen!.x + kitchen!.width / 2 - box.x;
  for (let y = kitchen!.y - box.y; y > 0; y -= 12) {
    const added = page.waitForResponse((r) => r.url().includes("/edits"), { timeout: 400 }).catch(() => null);
    await plan.click({ position: { x, y } });
    if (await added) break;
  }
  await expect(page.getByText("6 walls, 3 doors, 6 windows, 3 rooms")).toBeVisible();

  // Rename a room.
  await page.getByRole("button", { name: "Select", exact: true }).click();
  await plan.click({ position: { x: label!.x - box.x + 40, y: label!.y - box.y + 60 } });
  await page.getByLabel("Name").fill("Hall");
  await page.getByRole("button", { name: "Set", exact: true }).click();
  await expect(page.getByText("HALL", { exact: true }).or(page.getByText("Hall", { exact: true })).first()).toBeVisible();

  await page.getByRole("tab", { name: "First floor" }).click();
  await expect(page.getByLabel("First floor, rebuilt plan")).toBeVisible();
  await approveBuilding(page);
  await approveDesign(page, "Tropical");
  await buildModel(page);
  await expect(page.getByText("10 of 10 checks passed")).toBeVisible();
});

test("an office sheet whose layer names mislead", async ({ page }) => {
  await register(page, "Office sheet");
  await newProject(page, "Portico house");
  await page.locator("#files").setInputFiles(file("office.pdf"));
  await page.getByRole("button", { name: "Review drawings" }).click({ timeout: 90_000 });

  // Confirming without an answer to the wall question leaves it open.
  await page.getByRole("button", { name: "Confirm this drawing" }).click();
  await expect(page.getByText("Confirm the scale.")).toBeHidden();
  await expect(page.getByText(/^Confirm that the walls are on/)).toHaveCount(1);
  await expect(page.getByRole("button", { name: "Rebuild the plan" })).toBeHidden();
  await page.getByRole("button", { name: "Yes, these are the walls" }).click();
  await page.getByRole("button", { name: "Confirm this drawing" }).click();
  await page.getByRole("button", { name: "Rebuild the plan" }).click();
  await expect(page.getByText(/ventilator/).first()).toBeVisible();

  const accept = page.getByRole("button", { name: "Accept", exact: true });
  for (let left = await accept.count(); left > 0; left--) {
    await accept.first().click();
    await expect(accept).toHaveCount(left - 1);
  }
  await open(page, "Orientation");
  await expect(page.getByText(/^The plan shows free-standing columns, the entrance door and an outside stair there\.$/)).toBeVisible();
  await page.getByRole("button", { name: "Yes, this is the front" }).click();
  await expect(page.getByText(/looks like the front$/)).toBeHidden();
  await approveBuilding(page, false);
  await page.getByRole("button", { name: "Generate designs" }).first().click();
  await page.getByRole("button", { name: /^Generate \d designs?$/ }).click();
  // A flat roof gets a tower around the drawn stair. A pitched one leaves the stair out, and says so.
  await page.getByRole("button", { name: /Contemporary concept/ }).click();
  await expect(page.getByText(/^The plan shows 2 free-standing columns/)).toBeVisible();
  await expect(page.getByText(/^The plan shows a stair and 2 walls in front of the house.*with 18 risers up to the roof/)).toBeVisible();
  await expect(page.getByText(/^The garden, boundary wall, gate, paving and road are not on the plan/)).toBeVisible();
  await page.getByRole("button", { name: /Tropical concept/ }).click();
  await expect(page.getByText(/outside the house\. The model leaves them out\.$/)).toBeVisible();
});

test("a viewer can look but not work", async ({ page, browser }) => {
  const other = await (await browser.newContext()).newPage();
  const guest = await register(other, "Guest");
  await register(page, "Host");
  await newProject(page, "Shared house");
  await page.locator("#files").setInputFiles({ name: "plan.dxf", mimeType: "image/vnd.dxf", buffer: readFileSync(file("courtyard.dxf")) });
  await expect(page.getByRole("button", { name: "Review drawings" })).toBeVisible({ timeout: 90_000 });
  const address = page.url();

  await other.goto(address);
  await expect(other.getByText(/not found|does not exist/i).first()).toBeVisible();

  await open(page, "Project settings");
  await page.getByLabel("Add by email address").fill(guest);
  await page.getByLabel("Role", { exact: true }).selectOption("VIEWER");
  await page.getByRole("button", { name: "Add", exact: true }).click();
  await expect(page.getByText(guest)).toBeVisible();

  await other.goto(address);
  await expect(other.getByText("plan.dxf")).toBeVisible();
  await expect(other.getByRole("button", { name: "Choose files" })).toHaveCount(0);
  await other.goto(address.replace("drawings", "review"));
  await expect(other.getByText("One drawing unit is")).toBeVisible();
  await expect(other.getByRole("button", { name: "Confirm this drawing" })).toHaveCount(0);
  await expect(other.getByLabel("One drawing unit is")).toBeDisabled();
});

test("signing out and in again", async ({ page }) => {
  const email = await register(page, "Returning");
  await newProject(page, "Kept project");
  await page.getByRole("button", { name: "Log out" }).click();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill("wrong password 1");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("button", { name: "Log out" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Kept project" })).toBeVisible();
});
