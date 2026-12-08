# Cost audit: today so far: status

Design: [`docs/cost-audit-today.md`](../../docs/cost-audit-today.md) · Base branch: `epic/cost-audit-today` (one pull request into `main` at the end) · State: building

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Today so far, and honest dates | microservices-lab | | | | planned |

Status is one of: `planned`, `building` (the run has started), `in review` (the
pipeline's pull request is open), `merged` (into the epic branch).

## Decisions

- The user asked for: usage by type for yesterday and today (maybe a date dropdown) to compare today so far with
  yesterday; and the daily table's dates fixed (the heading said "to 2026-12-09" on 12-08, and 12-08 was missing),
  or at least made consistent if today's data comes later. As before, the user merges only the final pull request.
- Made here: two side-by-side day columns instead of a dropdown (comparison at a glance; still one request);
  inclusive dates everywhere, today labelled "so far", every day in the window shown with "–" for no data, and a
  note when Cost Explorer has nothing for today yet (it refreshes a few times a day); dates stay UTC.

## Next

Piece 1: open its `sdlc` issue with the design lines.
