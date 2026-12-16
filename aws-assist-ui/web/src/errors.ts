function learnerListError(error: unknown): string {
  return "Could not load learners: " + errorText(error);
}

function errorText(error: any): string {
  const message = String((error && error.message) || error || "");
  const id = error && error.request_id ? String(error.request_id) : "";
  return id ? `${message} (request ${id})` : message;
}
