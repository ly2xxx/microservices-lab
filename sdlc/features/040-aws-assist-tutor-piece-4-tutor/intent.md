<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-4@e8ec884 -->
# Intent: AWS assist tutor page

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
Learners can reach the tutor through API calls and stored conversations, but the browser page only shows the cluster diagram, so asking questions, reading answers, answering checks and tracking SAA-C03 progress are not practical. The diagram cannot turn a node into an explanation. Admins also have no page for adding or disabling learners. This costs learners the benefit of the tutor's history and progress, and costs the admin manual work.

## Outcome
In `aws-assist-ui`, `/` and `/api/graph` accept any valid login (the admin or an enabled learner) when `ASSIST_UI_TOKEN` is set; without it they stay open as today. The page keeps the diagram unchanged and adds a Tutor tab: learners get conversations (New with a mode `<select id="mode">`), messages, an ask box and SAA-C03 domain progress; each `TutorAnswer` shows summary, key concepts, in-this-cluster evidence, architect lens, exam-domain badge, common traps, the check question (four radio buttons then the result), and sources. Selecting a cluster-evidence node switches to the diagram and selects that node in its region. The admin sees the learner list with Add (token shown once) and Disable. The node detail panel offers `Explain this` for a learner to start an `explain` conversation with the node id and the question “Explain <label> (<kind>) in this cluster and why it matters for SAA-C03.”

The store, in both `MemoryStore` and `PostgresStore`, can record a quiz choice only once and report per-learner progress and domain counts. The API exposes learner-only `POST /api/messages/<id>/quiz` returning correctness, answer index and explanation, and `GET /api/progress` returning the four SAA-C03 domains in order with weights and quiz counts, usable by the admin with `?learner=<name>`.

## Done when
- With `ASSIST_UI_TOKEN` set, the admin and an enabled learner can open `/` and `/api/graph`; without it those routes stay open, and the Tutor tab appears beside the unchanged diagram.
- Both stores pass the store tests for `answer_quiz`, `progress` and `domain_counts`: a choice is set only once, another learner's or a missing message returns `None`, a second choice raises `AlreadyAnswered`, and results are per learner.
- `POST /api/messages/<id>/quiz` is learner-only and returns 404 for another learner's message or no check, 409 when already answered, 400 for a bad choice, and `200 {"correct", "answer_index", "explanation"}`; `GET /api/progress` returns the four domains in SAA-C03 order with weights 30, 26, 24, 20, and the admin can query a named learner (`404` unknown).
- The Tutor page uses `textContent` only, lets a learner create conversations, render every `TutorAnswer` section, answer the check question, view progress, and start an `explain` conversation from a node's `Explain this` button; its pure node-run functions produce progress rows, section order and node regions.
- The admin view lists learners and can Add (showing the token once) and Disable them.
- The existing tests still pass.

## Not in scope
- Changing graph collection, diagram layout or existing diagram behavior beyond switching to the diagram and selecting a node.
- New authentication methods, per-learner LiteLLM keys or TLS.
- Embeddings or pgvector, ingesting AWS documentation, or MCP tools that change the cluster.
- A web framework, CDN assets or `innerHTML` rendering.
- Redesigning the tutor answer shape or retrieval corpus.

## Open questions
- The design names the New conversation mode select but not its options; assume it offers the existing modes (`learn`, `quiz`, `compare`, `explain`) with `learn` as the default.
- The design says the admin queries progress with `?learner=<name>` and `404` for unknown names; assume a known but disabled learner still returns progress.
- The design adds `Explain this` to the node detail panel for a learner; assume the button is not shown to the admin.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-tutor.md#rules-for-every-piece`
- `docs/aws-assist-tutor.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-tutor.md#done`
- `docs/aws-assist-tutor.md#piece-4`

