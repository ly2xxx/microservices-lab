// The JSON the page reads, as aws-assist-ui/app.py sends it. Types only: this file compiles to nothing.

// GET /api/me (and POST /api/login's body): a learner, a named admin, or the machine credential (name null).
interface Me {
  name: string | null;
  admin: boolean;
}

// GET /api/graph: one graph per region (graph.py).
interface GraphNode {
  id: string;
  kind: string;
  label: string;
  flags?: string[];
  detail?: Record<string, any>;
}

interface Edge {
  from: string;
  to: string;
  label?: string;
}

interface GraphError {
  step: string;
  error: string;
}

interface Graph {
  region?: string;
  nodes?: GraphNode[];
  edges?: Edge[];
  errors?: GraphError[];
}

interface GraphData {
  generated?: string;
  regions?: string[];
  graphs: Graph[] | Record<string, Graph>;
}

// The tutor's answer (models.TutorAnswer) and what is stored around it.
interface Citation {
  chunk_id: string;
  source: string;
  tool?: string | null;
}

interface ClusterEvidence {
  node_id: string;
  why: string;
}

interface CheckQuestion {
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
}

interface Answer {
  schema_version?: string;
  services?: string[];
  summary?: string;
  key_concepts?: string[];
  in_this_cluster?: ClusterEvidence[];
  architect_lens?: Record<string, string>;
  exam_domain?: string | null;
  common_traps?: string[];
  check?: CheckQuestion | null;
  citations?: Citation[];
  confidence?: string;
  [key: string]: unknown;
}

interface Conversation {
  id: string;
  mode: string;
  title: string;
  node_id: string | null;
  created_at: string;
}

interface Message {
  id: number;
  conversation_id: string;
  question: string;
  answer: Answer;
  quiz_choice: string | null;  // models.Message: the chosen option index as text
  created_at: string;
}

// POST /api/messages/<id>/quiz
interface QuizOutcome {
  correct: boolean;
  answer_index: number;
  explanation?: string;
}

// GET /api/progress
interface DomainProgress {
  domain: string;
  weight: number;
  quiz_correct: number;
  quiz_total: number;
  topics_seen: number;
}

interface Progress {
  domains?: DomainProgress[];
}

// GET /api/admin/learners
interface LearnerRow {
  name: string;
  disabled: boolean;
  role?: string;
}

// What api() throws: the server's error, its HTTP status and the request id to find it in the pod log.
interface ApiError extends Error {
  status?: number;
  request_id?: string;
}

interface ApiOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

// Every id the page asks for is in its own markup (web/index.html), so here getElementById gives an element. The
// overload merges into the DOM's Document and is chosen first; code that may run without that markup (the drawers,
// applyViewAs on a stand-in document) still checks for null.
interface Document {
  getElementById(elementId: string): HTMLElement;
}
