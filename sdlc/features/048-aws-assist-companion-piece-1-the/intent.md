<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/aws-assist-companion.md#rules-for-every-piece,docs/aws-assist-companion.md#facts-the-plan-must-not-guess,docs/aws-assist-companion.md#piece-1@d12e237 -->
# Intent: Selected diagram node reaches the tutor answer

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A learner can open a tutor conversation from a box in the cluster diagram, but the answer ignores which box they selected; the conversation stores the node and never uses it. The learner has to repeat the context, and the answer can miss the node's links or describe it loosely. This costs study time and weakens trust in the tutor.

## Outcome
When a conversation is opened from a diagram node, the tutor answer is grounded in that node's record and its direct links, and the retrieval is shaped by the node's label and kind. The change most likely belongs in `aws-assist-ui`.

## Done when
- A node with both incoming and outgoing edges produces a focus record with the node's `id`, `kind`, `label`, `detail`, `flags` and every touching edge as a link in graph order; an empty or unknown node id produces no focus.
- Asking with a focus includes a `Focus node:` line with the focus record and the rule to ground the answer in it and claim nothing beyond it; the system prompt version is `aws-assist-tutor-v2`.
- A routed question for a conversation created with a node id retrieves with that node's label and kind added to the query and passes the focus to the tutor; a conversation without a node id behaves as before.
- Tests cover focus links, unknown and missing ids, the focused system prompt, and the routed prompt; the existing tutor version and `ask` call pins are updated.
- The existing tests still pass.

## Not in scope
The later AWS assist companion pieces, their tools server, and any deployment, workflow or settings changes. No new GitHub secret or variable and no new Python package. No page-behaviour change beyond the node id already stored by the diagram.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/aws-assist-companion.md#rules-for-every-piece`
- `docs/aws-assist-companion.md#facts-the-plan-must-not-guess`
- `docs/aws-assist-companion.md#piece-1`

