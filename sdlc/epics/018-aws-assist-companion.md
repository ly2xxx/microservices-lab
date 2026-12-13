# 018 aws-assist-companion

The design is `docs/aws-assist-companion.md`. Every piece is one `sdlc-github` feature and one pull request into
`main`; a piece starts only after the piece before it is merged.

| Piece | Feature | Pull request | State |
| :-- | :-- | :-- | :-- |
| 1. The selected node reaches the answer | `048-aws-assist-companion-piece-1-the` | #394 | merged |
| 2. The chat comes first | | | planned |
| 3. The tools server | | | planned |
| 4. The tools server deploys | | | planned |
| 5. The tutor asks the tools server | | | planned |

## Deviations

- Piece 1: the question route answers `201` for a created message, not the `200` its Definition of done said; the
  tests follow the code. The plan's `_answer` import collides with the companion test module's own helper, so the
  routes' helper is imported as `_route_answer`. The document's retrieval expression is `focus['label']` /
  `focus['kind']` (top level, as `focus_node` returns them).

