// An error as the page shows it: the message, then the request id to find it in the pod log (X-Request-Id).
// The chat under the diagram: a learner's own; the admin's only while viewing as a learner (read-only).
function chatVisible(me: Partial<Me> | null | undefined, viewAs: string | null | undefined): boolean {
  if (!me) return false;
  if (me.admin === true) {
    return typeof viewAs === "string" && viewAs.length > 0;
  }
  return typeof me.name === "string" && me.name.length > 0 && !me.admin;
}

// "Explain this" on a box: the docked chat shows, scrolls into view and takes the focus; the diagram stays.
function showChat(doc: Document): void {
  const chat = doc.getElementById("chat");
  if (chat) {
    chat.hidden = false;
    chat.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  const question = doc.getElementById("question");
  if (question) question.focus();
}

// ---------------------------------------------------------------- the tutor (pure: tests run these with node)
const ANSWER_SECTIONS = ["summary", "key concepts", "in this cluster", "architect lens", "exam-domain badge",
  "common traps", "check question", "sources"];

// The progress strip's rows, in the order the API gives (SAA-C03: secure, resilient, performant, cost).
function progressRows(progress: Progress | null | undefined): DomainProgress[] {
  return ((progress && progress.domains) || []).map((d) => ({ domain: d.domain, weight: d.weight,
    quiz_correct: d.quiz_correct, quiz_total: d.quiz_total, topics_seen: d.topics_seen }));
}

// The titles of a TutorAnswer's sections, in the order the page shows them. A chat answer has no exam material, so
// only the titles the answer actually fills are returned; the order never changes.
const ANSWER_SECTION_KEYS: Record<string, string> = {
  "summary": "summary", "key concepts": "key_concepts", "in this cluster": "in_this_cluster",
  "architect lens": "architect_lens", "exam-domain badge": "exam_domain", "common traps": "common_traps",
  "check question": "check", "sources": "citations",
};

// The citations an answer has against live tools (the rest are retrieved chunks).
function toolCitations(answer: Answer | null | undefined): Citation[] {
  if (!answer || !answer.citations) return [];
  return answer.citations.filter((citation) => citation && typeof citation.tool === "string"
    && citation.tool.trim() !== "");
}

function hasContent(value: unknown): boolean {
  if (value === null || value === undefined) return false;
  if (Array.isArray(value)) return value.length > 0;
  if (typeof value === "string") return value.trim().length > 0;
  if (typeof value === "object") return Object.keys(value).length > 0;
  return Boolean(value);
}

function answerSections(answer: Answer | null | undefined): string[] {
  // No answer at all keeps the full skeleton (the page's pinned order); a real answer shows only what it fills.
  if (!answer || Object.keys(answer).length === 0) return ANSWER_SECTIONS.slice();
  const titles = ANSWER_SECTIONS.filter((title) => hasContent(answer[ANSWER_SECTION_KEYS[title]]));
  // Live tool evidence is its own section, last, and only when a citation names a tool.
  if (toolCitations(answer).length > 0) titles.push("Tool evidence");
  return titles;
}

// The practice switch: the exam scorecard and the mode picker only when it is on.
function practiceVisibility(on: unknown): { progress: boolean; mode: boolean } {
  return { progress: Boolean(on), mode: Boolean(on) };
}

// A new conversation is a chat unless practice is on.
function conversationMode(practiceOn: boolean, selectedMode: string): string {
  return practiceOn ? selectedMode : "learn";
}

// Only a learner can ask the tutor (GET /api/me: {name, admin}).
function canExplain(me: (Me & { role?: string }) | null | undefined): boolean {
  return !!me && (me.role === "learner" || (me.admin === false && !!me.name));
}

// What the page says after a check question is answered (POST /api/messages/<id>/quiz).
function checkResultText(outcome: QuizOutcome, options: string[] | null | undefined): string {
  const right = "option " + (outcome.answer_index + 1) + " (" + (options || [])[outcome.answer_index] + ")";
  return (outcome.correct ? "Right: " : "Not quite: the answer is ") + right + ". " + (outcome.explanation || "");
}

function explainQuestion(node: { label: string; kind: string }): string {
  return "Explain " + node.label + " (" + node.kind + ") in this cluster and why it matters for SAA-C03.";
}
