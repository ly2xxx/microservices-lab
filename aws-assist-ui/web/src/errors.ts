function learnerListError(error) {
  return "Could not load learners: " + errorText(error);
}

function errorText(error) {
  const message = String((error && error.message) || error || "");
  const id = error && error.request_id ? String(error.request_id) : "";
  return id ? `${message} (request ${id})` : message;
}
