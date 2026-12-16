function loginView(me: Me | null, status: number): "login" | "app" {
  return status === 401 ? "login" : "app";
}

function whoLabel(me: Me | null | undefined): string {
  if (!me) return "";
  if (me.admin === true) return "admin";
  return typeof me.name === "string" && me.name.length > 0 ? me.name : "";
}

// The admin's read-only view-as: the learner whose rows the Tutor tab shows (?learner=<name> on the reads).
function viewAsQuery(me: Me | null | undefined, name: string | null | undefined): string {
  if (!me || me.admin !== true || !name) return "";
  return "?learner=" + encodeURIComponent(name);
}

function viewAsOptions(learners: LearnerRow[] | null | undefined): { value: string; label: string }[] {
  const options = [{ value: "", label: "— pick a learner —" }];
  for (const learner of learners || []) {
    options.push({ value: learner.name, label: learner.name });
  }
  return options;
}

function viewAsVisibility(name: string | null | undefined) {
  const selected = Boolean(name);
  return {
    progress: selected,
    conversations: selected,
    tutorMain: selected,
    banner: selected,
    newConversation: !selected,
    modeLabel: !selected,
    ask: !selected,
    checkButtons: !selected,
  };
}

function viewAsBannerText(name: string | null | undefined): string {
  return name ? `Viewing as ${name} (read-only)` : "";
}

// Applies a view-as choice to the page (doc is the document, or a stand-in in tests).
function applyViewAs(doc: Document, name: string): void {
  const state = viewAsVisibility(name);
  doc.getElementById("progress").hidden = !state.progress;
  doc.getElementById("conversations").hidden = !state.conversations;
  doc.getElementById("tutor-main").hidden = !state.tutorMain;
  // Only the admin views as someone (accounts piece 2); the stand-in documents in its tests have no #chat.
  const chat = doc && typeof doc.getElementById === "function" ? doc.getElementById("chat") : null;
  if (chat) chat.hidden = !chatVisible({ admin: true }, name);
  // Picking a learner in View as: close the admin's drawer so their chat is in sight (not on a list reload).
  if (name && doc.activeElement && doc.activeElement.id === "view-as") closeAdminDrawer();
  const banner = doc.getElementById("view-as-banner");
  banner.hidden = !state.banner;
  banner.textContent = viewAsBannerText(name);
  doc.getElementById("new-conversation").hidden = !state.newConversation;
  const modeLabel = doc.querySelector('label[for="mode"]') as HTMLElement | null;
  if (modeLabel) modeLabel.hidden = !state.modeLabel;
  doc.getElementById("ask").hidden = !state.ask;
  for (const button of doc.querySelectorAll("[data-check-answer]") as NodeListOf<HTMLElement>) {
    button.hidden = !state.checkButtons;
  }
}

function populateViewAs(doc: Document, learners: LearnerRow[]): void {
  const select = doc.getElementById("view-as") as HTMLSelectElement;
  const previous = select.value;
  const options = viewAsOptions(learners);
  select.replaceChildren();
  for (const option of options) {
    const element = doc.createElement("option");
    element.value = option.value;
    element.textContent = option.label;
    select.appendChild(element);
  }
  select.value = options.some((option) => option.value === previous) ? previous : "";
  applyViewAs(doc, select.value);
}

function selectedLearnerName(doc: Document): string {
  const select = doc.getElementById("view-as") as HTMLSelectElement | null;
  return select ? (select.value || "") : "";
}

function learnerQuery(me: Me | null, doc: Document): string {
  return viewAsQuery(me, selectedLearnerName(doc));
}

// The admin gives a learner a new token (POST /api/admin/learners/<name>/token): shown once.
function tokenMessage(name: string, token: string): string {
  return `New token for ${name} (shown once, give it to them now): ${token}`;
}

function tokenConfirm(name: string): string {
  return `Give ${name} a new token? The old one stops working.`;
}

function tokenPath(name: string): string {
  return `/api/admin/learners/${encodeURIComponent(name)}/token`;
}

function newTokenButtonLabel(learner: LearnerRow): string {
  return "New token";  // on every row: a reset also enables a disabled learner
}

function applyTokenReset(learner: LearnerRow, token: string): { message: string; learner: LearnerRow } {
  return { message: tokenMessage(learner.name, token), learner: { name: learner.name, disabled: false } };
}

// The header's identity chip: who is logged in, their role, and, while an admin views as a learner, that read-only
// view (the name stays the account's own; the nameless machine credential is "admin"). Nobody logged in: null.
function identityChip(
    me: Me | null | undefined,
    viewAs: string | null | undefined
): { name: string; role: string; readOnly: boolean } | null {
    if (!me || whoLabel(me) === "") return null;
    const name = me.name || whoLabel(me);
    if (me.admin && viewAs) return { name, role: viewAsBannerText(viewAs), readOnly: true };
    return { name, role: me.admin ? "Admin" : "Learner", readOnly: false };
}

const SESSION_ENDED = "Your session ended. Log in again.";

// What the login card says when a request answers 401: nothing on a first visit, SESSION_ENDED once someone was in.
function loginMessage(me: Me | null | undefined, status: number): string {
    return status === 401 && whoLabel(me) !== "" ? SESSION_ENDED : "";
}

// An account's role as the admin's list shows it.
function roleLabel(role: string | null | undefined): string {
    return role === "admin" ? "Admin" : "Learner";
}

// The admin's own row: no Disable or New token (the server answers 409 to both).
function isOwnRow(me: Me | null | undefined, learner: LearnerRow): boolean {
    return !!me && !!me.admin && typeof me.name === "string" && me.name === learner.name;
}

// The page passes its api(); the default names the one main.ts defines (types only: nothing is emitted for this).
declare function api(path: string, options?: any): Promise<any>;
async function requestNewToken(name: string, confirmFn: (message: string) => boolean = confirm, apiFn = api) {
  if (!confirmFn(tokenConfirm(name))) return null;
  return apiFn(tokenPath(name), { method: "POST" });
}
