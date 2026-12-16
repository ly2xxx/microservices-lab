function loginView(me, status) {
  return status === 401 ? "login" : "app";
}

function whoLabel(me) {
  if (!me) return "";
  if (me.admin === true) return "admin";
  return typeof me.name === "string" && me.name.length > 0 ? me.name : "";
}

// The admin's read-only view-as: the learner whose rows the Tutor tab shows (?learner=<name> on the reads).
function viewAsQuery(me, name) {
  if (!me || me.admin !== true || !name) return "";
  return "?learner=" + encodeURIComponent(name);
}

function viewAsOptions(learners) {
  const options = [{ value: "", label: "— pick a learner —" }];
  for (const learner of learners || []) {
    options.push({ value: learner.name, label: learner.name });
  }
  return options;
}

function viewAsVisibility(name) {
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

function viewAsBannerText(name) {
  return name ? `Viewing as ${name} (read-only)` : "";
}

// Applies a view-as choice to the page (doc is the document, or a stand-in in tests).
function applyViewAs(doc, name) {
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
  const modeLabel = doc.querySelector('label[for="mode"]');
  if (modeLabel) modeLabel.hidden = !state.modeLabel;
  doc.getElementById("ask").hidden = !state.ask;
  for (const button of doc.querySelectorAll("[data-check-answer]")) {
    button.hidden = !state.checkButtons;
  }
}

function populateViewAs(doc, learners) {
  const select = doc.getElementById("view-as");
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

function selectedLearnerName(doc) {
  const select = doc.getElementById("view-as");
  return select ? (select.value || "") : "";
}

function learnerQuery(me, doc) {
  return viewAsQuery(me, selectedLearnerName(doc));
}

// The admin gives a learner a new token (POST /api/admin/learners/<name>/token): shown once.
function tokenMessage(name, token) {
  return `New token for ${name} (shown once, give it to them now): ${token}`;
}

function tokenConfirm(name) {
  return `Give ${name} a new token? The old one stops working.`;
}

function tokenPath(name) {
  return `/api/admin/learners/${encodeURIComponent(name)}/token`;
}

function newTokenButtonLabel(learner) {
  return "New token";  // on every row: a reset also enables a disabled learner
}

function applyTokenReset(learner, token) {
  return { message: tokenMessage(learner.name, token), learner: { name: learner.name, disabled: false } };
}

// The page passes its api(); the default names the one main.ts defines (types only: nothing is emitted for this).
declare function api(path: string, options?: any): Promise<any>;
async function requestNewToken(name, confirmFn = confirm, apiFn = api) {
  if (!confirmFn(tokenConfirm(name))) return null;
  return apiFn(tokenPath(name), { method: "POST" });
}
