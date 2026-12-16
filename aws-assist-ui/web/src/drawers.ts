// The two drawers (history; the admin's learners): one open at a time. Top level, so applyViewAs can close the
// admin's; a no-op where there is no document (node tests).
function setDrawerOpen(drawer, toggle, open) {
  if (!drawer || !toggle) return;
  drawer.hidden = !open;
  toggle.setAttribute("aria-expanded", open ? "true" : "false");
}

function closeAdminDrawer() {
  if (typeof document === "undefined") return;
  setDrawerOpen(document.getElementById("admin-drawer"), document.getElementById("admin-toggle"), false);
}

function closeHistoryDrawer() {
  if (typeof document === "undefined") return;
  setDrawerOpen(document.getElementById("history-drawer"), document.getElementById("history-toggle"), false);
}

function openAdminDrawer() {
  closeHistoryDrawer();
  setDrawerOpen(document.getElementById("admin-drawer"), document.getElementById("admin-toggle"), true);
}

function openHistoryDrawer() {
  closeAdminDrawer();
  setDrawerOpen(document.getElementById("history-drawer"), document.getElementById("history-toggle"), true);
}
