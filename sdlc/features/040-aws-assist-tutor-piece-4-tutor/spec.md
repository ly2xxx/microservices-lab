<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/aws-assist-tutor.md#rules-for-every-piece,docs/aws-assist-tutor.md#facts-the-plan-must-not-guess,docs/aws-assist-tutor.md#done,docs/aws-assist-tutor.md#piece-4@648e7ea -->
## Summary
Adds the Tutor page to `aws-assist-ui` for learners and the learner-management view for the admin, keeping the existing diagram unchanged. It adds store methods and API routes for answering a check question once and reading SAA-C03 progress, and lets a learner start an `explain` conversation from a diagram node.

## Behaviour
1. Given `ASSIST_UI_TOKEN` is set and a valid admin Basic auth, when `GET /` is handled, then the page is served.
2. Given `ASSIST_UI_TOKEN` is set and a valid admin Basic auth, when `GET /api/graph` is handled with a `collect` callable, then the graph JSON is returned.
3. Given `ASSIST_UI_TOKEN` is set and an enabled learner’s Basic auth, when `GET /` is handled, then the page is served.
4. Given `ASSIST_UI_TOKEN` is set and an enabled learner’s Basic auth, when `GET /api/graph` is handled with a `collect` callable, then the graph JSON is returned.
5. Given `ASSIST_UI_TOKEN` is not set, when `GET /` is handled, then the page remains open as before.
6. Given `ASSIST_UI_TOKEN` is not set, when `GET /api/graph` is handled with a `collect` callable, then the graph remains open as before.
7. Given `ASSIST_UI_TOKEN` is set and the login is invalid or a disabled learner, when `GET /` or `GET /api/graph` is handled, then the existing unauthorised response is returned.
8. Given `MemoryStore.answer_quiz` receives a learner’s own message with `check` and `quiz_choice` still null, when called with a choice `0`–`3`, then it returns the `Message` with `quiz_choice` set.
9. Given a message already has `quiz_choice` set, when `answer_quiz` is called again for that message, then it raises `AlreadyAnswered`.
10. Given `answer_quiz` receives another learner’s message id or a missing message id, when called, then it returns `None`.
11. Given `PostgresStore.answer_quiz` SQL is inspected as text, when the update is checked, then it updates only a row matching `learner_id` and message id whose `quiz_choice` is null.
12. Given a learner has recorded quiz results, when `progress(learner_id)` is called, then it returns only that learner’s rows with `domain`, `service`, `quiz_correct`, and `quiz_total`.
13. Given a learner has no recorded quiz results, when `progress(learner_id)` is called, then it returns `[]`.
14. Given a learner has messages whose answers carry `exam_domain`, when `domain_counts(learner_id)` is called, then it returns counts for only that learner keyed by `exam_domain`.
15. Given a learner has no tutor messages, when `domain_counts(learner_id)` is called, then it returns `{}`.
16. Given a learner posts `{"choice": 0}`–`{"choice": 3}` to `POST /api/messages/<id>/quiz` for their own unanswered message with `check`, when the route succeeds, then it returns `200 {"correct": bool, "answer_index": int, "explanation": str}` from that `check`.
17. Given the quiz choice is correct, when `POST /api/messages/<id>/quiz` succeeds, then `record_quiz` adds `1` to both `quiz_total` and `quiz_correct` for `(answer.exam_domain, answer.services[0])`.
18. Given the quiz choice is wrong, when `POST /api/messages/<id>/quiz` succeeds, then `record_quiz` adds `1` to `quiz_total` and `0` to `quiz_correct` for `(answer.exam_domain, answer.services[0])`.
19. Given the message belongs to another learner, when `POST /api/messages/<id>/quiz` is called, then it returns `404` and records no quiz choice.
20. Given the message has no `check`, when `POST /api/messages/<id>/quiz` is called, then it returns `404`.
21. Given the message’s `quiz_choice` is already set, when `POST /api/messages/<id>/quiz` is called, then it returns `409`.
22. Given the request body has a missing, non-integer, or out-of-range `choice`, when `POST /api/messages/<id>/quiz` is called, then it returns `400`.
23. Given the login is the admin, when `POST /api/messages/<id>/quiz` is called, then it returns `403`.
24. Given there is no valid login, when `POST /api/messages/<id>/quiz` is called, then it returns the existing learner-only unauthorised response.
25. Given a learner has progress rows, when `GET /api/progress` is called as that learner, then it returns `{"domains": [...]}` with exactly the four domains in SAA-C03 order and weights `30`, `26`, `24`, `20`, each carrying `quiz_correct`, `quiz_total`, and `topics_seen`.
26. Given a learner has no quiz rows and no tutor messages, when `GET /api/progress` is called as that learner, then every returned domain has `quiz_correct` `0`, `quiz_total` `0`, and `topics_seen` `0`.
27. Given the admin calls `GET /api/progress?learner=<name>` for a known learner, when handled, then it returns that learner’s progress in the same four-domain shape.
28. Given the admin calls `GET /api/progress?learner=<name>` for an unknown learner, when handled, then it returns `404`.
29. Given the served page is loaded, when the Tutor tab is selected, then `#tutor-view` is shown and `#diagram-view` is hidden; when the Diagram tab is selected, then the existing `#diagram-view` is shown and the diagram remains unchanged.
30. Given a `TutorAnswer`, when `answerSections(answer)` is called, then it returns the section titles in this order: `summary`, `key concepts`, `in this cluster`, `architect lens`, `exam-domain badge`, `common traps`, `check question`, `sources`.
31. Given a `TutorAnswer` is rendered in `#messages`, when the page fills the answer, then all eight sections appear in that order and model text is set only with `textContent`.
32. Given a `TutorAnswer` has `check`, when it is rendered, then four radio buttons are shown and after a choice is submitted the result shows correctness, answer index, and explanation.
33. Given a `TutorAnswer` has `check` null, when it is rendered, then no radio buttons and no check result are shown.
34. Given a `TutorAnswer` has `in_this_cluster` evidence, when the learner selects a node id, then the page switches to the diagram, uses `regionOfNode(data, id)` to choose that node’s region, and calls `selectNode(id)`.
35. Given graph data and a node id, when `regionOfNode(data, id)` is called, then it returns the `region` containing that node, or `null` when the id is absent.
36. Given the `GET /api/progress` response, when `progressRows(progress)` is called, then it returns one row per returned domain preserving the four-domain order.
37. Given `GET /api/me` identifies the login as a learner, when the Tutor tab renders, then `#conversations`, `#messages`, `#ask`, and `#progress` are shown.
38. Given the learner opens New conversation, when the mode control is rendered, then `#mode` is a `<select id="mode">` with `learn`, `quiz`, `compare`, and `explain`, defaulting to `learn`.
39. Given the learner starts a New conversation with a selected mode, when the page handles it, then it uses the existing conversation route and adds the returned conversation to `#conversations`.
40. Given the learner submits a question from `#question`, when the page handles it, then it uses the existing message route and appends the returned message to `#messages`.
41. Given a learner views a node detail panel, when `Explain this` is clicked, then the page creates an `explain` conversation with `node_id` and asks exactly `Explain <label> (<kind>) in this cluster and why it matters for SAA-C03.`
42. Given the admin views a node detail panel, when it is rendered, then `Explain this` is not shown.
43. Given `GET /api/me` identifies the login as the admin, when the Tutor tab renders, then `#learners` is shown and the existing learner list is displayed.
44. Given the admin adds a learner, when the add succeeds, then the new learner appears in `#learners` and the generated token is shown once.
45. Given the admin disables a learner, when the existing disable route succeeds, then that learner’s row shows `disabled: true`.
46. Given `index.html` is inspected, when the safety checks run, then there is no CDN and no `innerHTML`; model and learner text use `textContent` only.
47. Given the repository’s offline pytest suite is run, when it completes, then the existing tests still pass.

## Interfaces
**`aws-assist-ui/store.py`**
- `class AlreadyAnswered(Exception)` — new exception, alongside `DuplicateLearner` and `LearnerNotFound`.
- `Store.answer_quiz(self, learner_id: int, message_id: int, choice: int) -> Message | None` — new; implemented by `MemoryStore` and `PostgresStore`. It sets `quiz_choice` only while null, returns `None` for another learner’s or a missing message, and raises `AlreadyAnswered` on a second choice.
- `Store.progress(self, learner_id: int) -> list[dict]` — new; each dict has `domain`, `service`, `quiz_correct`, `quiz_total`.
- `Store.domain_counts(self, learner_id: int) -> dict[str, int]` — new; keys are the `TutorAnswer.exam_domain` values.
- `Store.record_quiz(self, learner_id: int, domain: str, service: str, quiz_correct: int, quiz_total: int) -> None` — existing signature is used unchanged by the quiz route.

**`aws-assist-ui/app.py`**
- `authenticate(settings: Settings, store: Store | None, authorization: str | None) -> Auth` — signature unchanged; `/` and `/api/graph` now accept `Auth.valid` when `ASSIST_UI_TOKEN` is set.
- `make_handler(settings: Settings, page: str, collect=None, store: Store | None = None)` — signature unchanged; routes below are handled by the returned handler.
- `POST /api/messages/<id>/quiz` — request body `{"choice": 0-3}`; learner only; `200 {"correct": bool, "answer_index": int, "explanation": str}`, plus `404`, `409`, `400`, `403`, and the existing unauthorised learner-only response.
- `GET /api/progress` — learner only; admin must use `?learner=<name>`; response `{"domains": [{"domain": str, "weight": int, "quiz_correct": int, "quiz_total": int, "topics_seen": int}, ...]}` with domains `secure`, `resilient`, `performant`, `cost` and weights `30`, `26`, `24`, `20`.
- `GET /api/me` — named by the design so the page can choose the learner or admin view; its exact JSON shape is not given in the facts and is listed under Open questions.

**`aws-assist-ui/index.html`**
- DOM ids: `#tab-diagram`, `#tab-tutor`, `#diagram-view`, `#tutor-view`, `#conversations`, `#messages`, `#ask`, `#question`, `#progress`, `#mode`, `#learners`.
- Existing diagram ids and `selectNode(id)` are reused; the node detail panel gains an `Explain this` button for learners.
- Pure functions run by the existing `node -e` test helper:
  - `progressRows(progress)` -> rows, one per `progress.domains` entry, preserving the four-domain order.
  - `answerSections(answer)` -> `string[]` in the order `summary`, `key concepts`, `in this cluster`, `architect lens`, `exam-domain badge`, `common traps`, `check question`, `sources`.
  - `regionOfNode(data, id)` -> the region string containing `id`, or `null` when absent.

## Out of scope
- Changing graph collection, diagram layout, or existing diagram behaviour beyond switching to the diagram and selecting a node.
- New authentication methods, per-learner LiteLLM keys, or TLS.
- Embeddings or pgvector, ingesting AWS documentation, or MCP tools that change the cluster.
- A web framework, CDN assets, or `innerHTML` rendering.
- Redesigning the `TutorAnswer` shape or the retrieval corpus.

## Open questions
- The design names `GET /api/me` but the facts do not give its response shape. Assumed it returns enough identity to distinguish a learner from the admin, consistent with the existing `Auth` decision; the exact JSON field names must be pinned before implementation.
- The facts give `GET /api/admin/learners` and the disable response `{"name", "disabled": true}`, but not the Add learner route or response. Assumed the existing Piece 2 admin learner route returns the created learner and its one-time token.
- The mode select options are not named in the design. Assumed the existing modes `learn`, `quiz`, `compare`, `explain`, with `learn` as the default.
- The design says the admin queries progress with `?learner=<name>` and returns `404` for unknown names. Assumed a known but disabled learner still returns progress.
- The design adds `Explain this` for a learner. Assumed the button is not shown to the admin.
- `Message.quiz_choice` is `str | None`, while the API choice is `0`–`3`. Assumed `answer_quiz` stores the choice as `str(choice)`.
- The pure functions’ exact display labels and row shapes are not quoted. Assumed `answerSections` returns the eight section labels in the design’s order, `progressRows` returns one row per progress domain, and `regionOfNode` returns `null` for a missing id.
