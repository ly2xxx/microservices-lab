# Cost audit: today so far: status

Design: [`docs/cost-audit-today.md`](../../docs/cost-audit-today.md) · Base branch: `epic/cost-audit-today` (one pull request into `main` at the end) · State: complete (awaiting the final pull request)

| Piece | Repository | Feature | Issue | Pull request | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1: Today so far, and honest dates | microservices-lab | 029-cost-audit-today-piece-1-today | #221 | #226 | merged |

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

The piece is merged into `epic/cost-audit-today`, and the `base:` line is removed. One pull request takes the epic
into `main`, for the owner to review and merge.

## Deviations and follow-ups

- Piece 1: the plan assumed a copy of the script in `README.md` (there is none) and a Cost Explorer target without its
  prefix; its usage-table test text contradicted itself (A with and without a today amount); an earlier test pinned
  the one-argument render calls. After the Ollama review (#227): day columns show for a section without rows, the
  today note is tested in Node (placed after the table, replaced not stacked, absent with today's data), and the README
  test checks the dash's meaning. Kept: no today note when the section shows an error. Checked by hand in Chromium.
  Not testable here: when Cost Explorer first shows today's rows on the owner's account.
