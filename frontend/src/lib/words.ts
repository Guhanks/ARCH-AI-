/** Words for the codes the server uses. */
const WORDS: Record<string, string> = {
  FLOOR_PLAN: "Floor plan", SITE_PLAN: "Site plan", ROOF_PLAN: "Roof plan", SECTION: "Section", ELEVATION: "Elevation",
  SCHEDULE: "Schedule", DETAIL: "Detail", UNKNOWN: "Not known", MIXED: "Several drawings",
  NEEDS_REVIEW: "Needs review", UPLOADED: "Uploaded", READING: "Reading", CONFIRMED: "Confirmed", FAILED: "Failed",
  DRAFT: "Draft", APPROVED: "Approved", SUPERSEDED: "Replaced", PROPOSED: "Proposed", REJECTED: "Rejected",
  NEEDS_REVISION: "Needs revision", INSUFFICIENT_INFORMATION: "Information missing",
  VALIDATED: "Passed validation", BUILT: "Built", QUEUED: "Queued", RUNNING: "Working", SUCCEEDED: "Ready",
  CANCELLED: "Cancelled", WAITING_FOR_USER: "Waiting for you", READY: "Waiting for you", ACCEPTED: "Accepted",
  DISCARDED: "Discarded", REFUSED: "Not possible",
  L_SHAPED: "L-shaped", U_SHAPED: "U-shaped", T_SHAPED: "T-shaped", MULTI_BLOCK: "Several blocks",
  CONTEMPORARY: "Contemporary", MINIMALIST: "Minimalist", TROPICAL: "Tropical", TRADITIONAL: "Traditional",
  DAY: "Clear day", OVERCAST: "Overcast", GOLDEN_HOUR: "Golden hour", EVENING: "Evening, lamps on",
  DRAFT_QUALITY: "Draft", STANDARD: "Standard", HIGH: "High",
  street: "From the street", front: "Front", rear: "Rear", left: "Left", right: "Right", perspective_front: "Front perspective",
  perspective_rear: "Rear perspective", aerial: "From above",
  RULE_BASED: "Rule-based", AI: "AI",
  N: "North", NE: "North-east", E: "East", SE: "South-east", S: "South", SW: "South-west", W: "West", NW: "North-west",
  FIN: "Fin", SCREEN: "Screen", BAND: "Floor band", VENEER: "Wood veneer", PAVERS: "Paving blocks",
  STAIR_WALL: "Stair tower wall", STAIR_ROOF: "Stair tower roof", STAIR: "Stair", GLAZING: "Glazing", PORCH_FLOOR: "Portico floor",
  PORCH_ROOF: "Portico roof", PIER: "Pier", LIGHT: "Lamp", BOUNDARY_WALL: "Boundary wall", GATE: "Gate", PAVING: "Paving", LAWN: "Garden",
  STAIR_TOWER: "Stair tower", PORCH: "Portico", SETTING: "Around the house",
};
const STAGES: Record<string, string> = {
  drawing_intelligence: "Reading the drawing", geometry_reconstruction: "Rebuilding the plan", drawing_review: "Drawing review",
  orientation: "Finding north", building_classification: "Recognising the shape", architectural_reasoning: "Studying rooms and entrances",
  multi_floor: "Aligning floors", geometry_review: "Building review", exterior_design: "Designing", adaptability: "Checking the fit",
  geometry_construction: "Building in 3D", compliance: "Measuring the model", structural_plausibility: "Noting points for the engineer",
  material_rendering: "Preparing materials", blender_render: "Rendering", visual_qa: "Checking the images",
  revision_management: "Understanding the change", impact_analysis: "Comparing every part", revision_review: "Your decision",
  export_delivery: "Packing the files",
};
const WORKFLOWS: Record<string, string> = {
  analysis: "Reading a drawing", building: "Rebuilding the building", concept: "Designing exteriors", model: "Building the 3D model",
  render: "Rendering", revision: "Preparing a change", export: "Packing an export",
};
const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).toLowerCase().replaceAll("_", " ");

export const word = (code: string | null | undefined) => (code ? (WORDS[code] ?? sentence(code)) : "–");
export const stage = (code: string) => STAGES[code] ?? sentence(code);
export const workflow = (code: string) => WORKFLOWS[code] ?? sentence(code);
export const floorName = (i: number) =>
  i === 0 ? "Ground floor" : i < 0 ? `Basement ${-i}` : i <= 3 ? ["First", "Second", "Third"][i - 1] + " floor" : `Floor ${i}`;

export const metres = (v: number | null | undefined, digits = 2) => (v == null ? "–" : `${v.toFixed(digits)} m`);
export const size = (bytes: number | null) =>
  bytes == null ? "–" : bytes < 1e6 ? `${Math.max(1, Math.round(bytes / 1e3))} KB` : `${(bytes / 1e6).toFixed(1)} MB`;
export function when(iso: string): string {
  const d = new Date(iso);
  const minutes = (Date.now() - d.getTime()) / 60_000;
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${Math.floor(minutes)} min ago`;
  const sameDay = d.toDateString() === new Date().toDateString();
  const time = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return sameDay ? `today, ${time}` : `${d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })}, ${time}`;
}
export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
