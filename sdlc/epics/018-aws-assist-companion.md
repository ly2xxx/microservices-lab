# 018 aws-assist-companion

The design is `docs/aws-assist-companion.md`. Every piece is one `sdlc-github` feature and one pull request into
`main`; a piece starts only after the piece before it is merged.

| Piece | Feature | Pull request | State |
| :-- | :-- | :-- | :-- |
| 1. The selected node reaches the answer | `048-aws-assist-companion-piece-1-the` | #394 | merged |
| 2. The chat comes first | `049-aws-assist-companion-piece-2-the` | #400 | merged |
| 3. The tools server | | | planned |
| 4. The tools server deploys | | | planned |
| 5. The tutor asks the tools server | | | planned |

## Deviations

- Piece 1: the question route answers `201` for a created message, not the `200` its Definition of done said; the
  tests follow the code. The plan's `_answer` import collides with the companion test module's own helper, so the
  routes' helper is imported as `_route_answer`. The document's retrieval expression is `focus['label']` /
  `focus['kind']` (top level, as `focus_node` returns them).
- Piece 2: `ANSWER_SECTIONS` holds plain titles, so `ANSWER_SECTION_KEYS` + `hasContent` replace the plan's
  `sectionKey`/`sectionTitle`; the frozen `test_answer_sections_order` pins `answerSections({})` to all eight titles,
  so an answer-less call keeps the skeleton and only real answers are filtered. `newConversation` honours an explicit
  mode, so `anchorNode` is always `learn` and the New button keeps the practice rule. Windows cannot run the `_node`
  helper (`node -e` argument limit), so page assertions are judged by the phase check on ubuntu. Open cosmetic gap for
  piece 5: hiding `#mode` leaves its "Mode" label text visible, and `#practice` sits with the conversation controls.

