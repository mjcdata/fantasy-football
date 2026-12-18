# AGENTS.md

Notes for AI agents working in this repo. Build this up over time.

Follow the shared [Coding Standards](https://github.com/mjcdata/ai-lab/blob/main/STANDARDS.md) alongside the repo-specific instructions below.

## What this repo is

Home for the ESPN fantasy football league "The Fantasy Elite
Invitational" (league ID 1024594508). The end-of-season awards site is one
feature of this repo, not the whole repo. The awards site is
`fantasy-elite-awards.html` (self-contained, dark theme).

## Current season

Season-specific facts. Update this block when a new season starts; the rest
of this file is season-independent.

- Season: 2026
- Teams: 10
- Malcolm's team: The Empire (teamId 1)
- Regular season ends: Week 14
- Playoff teams: 4, seeded by total points scored
- Awards computed through: Week 14 (final regular season; all 13 awards
  final with full podiums, finalized Dec 15, 2026 — see README)

## How the awards are computed

- Run the manual refresh documented in README. It checks season- and week-keyed
  matchup rosters and official scores, and writes a verification report.
- Use exact-week actual scores. Distinguish active slots, bench (20), and IR (21).
- Historical bench coverage needs independent evidence before either bench-dependent
  award can be finalized. Coaching uses an eligible per-week lineup.
- The final regular-season refresh ran Dec 15, 2026 (ESPN in Week 15, all 140
  team-weeks reconciled exactly). The awards were finalized the same day
  after independent verification; each award shows its full podium. Review
  the report before updating the local displays and the status above.
- When the published feed matches `recaps/finalized-awards.json`, preserve the
  three reviewed displays during a refresh for that season. The audit still runs.
  Update the record only after a new recap is reviewed and finalized.
- Generate Boom or Bust from each team’s highest minus lowest verified regular-
  season weekly score. Do not carry the reviewed 2026 exception into a new season.
- Keep historical winners and carryover notes in the recap files, not in the
  calculation, renderer, or refresh script.

## ESPN API gotchas

- Never hardcode the ESPN `proTeamId` → team abbreviation map; it does not
  match the common listing. Derive it from the NFL scoreboard response
  (`site.api.espn.com/.../nfl/scoreboard`), where each competitor carries its
  ESPN team id and abbreviation.
- Pending waiver claims live on the roster entry
  (`teams[].roster.entries[].pendingTransactionIds`), not on the player. Never
  infer "no claim filed" from an unchanged roster.
- Treat `mRoster` as current membership. When using historical matchups,
  inspect the requested scoring week's `rosterForCurrentScoringPeriod` under
  the matching schedule entry. The field named `rosterForMatchupPeriod` did
  not preserve operating slot assignments in the 2026 audit.
- 2025 season data is not accessible via ESPN's read API for this league, and
  no transaction history is available (`mTransactions` returns empty), so there
  is no year-over-year comeback award or waiver-activity award.
- Judge a WR matchup by the position split (fantasy points allowed to WRs),
  not the opponent's overall record or points allowed.
- Standings and records can lag a completed week by a day or more.

## New season checklist

- Update the Current season block above (season year, team count, final
  regular-season week, playoff teams and seeding rule — verify them all, they
  can change if teams are added).
- Confirm the league ID is still 1024594508.
- Recompute the awards from scratch for the new season; do not carry over
  last season's winners.

## Theme and files

- Dark theme throughout: deep green-black background, gold and green accents.
  The site and `banner.png` both follow it.
- `fantasy-elite-awards.html` — the awards site (one feature).
- `awards.json` — minimal published results feed consumed by the portfolio. Refresh with the HTML and README after review.
- `banner.png` — README banner image.
- `README.md` — what the repo is, the award list, and how the numbers were computed.
- `AGENTS.md` — this file.

## Pushing changes

- Changes go through pull requests (Malcolm's direction, Dec 15, 2026):
  push to a branch, open a PR, and Malcolm merges it. No direct pushes
  to main.
- Keep the docs in sync: when a change affects the README or this file (a
  new feature, new season values, a changed method), update them in the same
  PR.
- Hosting: GitHub Pages serves `fantasy-elite-awards.html` from the main
  branch root, so merging a PR that updates the file publishes it
  automatically.
  Live URL: https://mjcdata.github.io/fantasy-football/fantasy-elite-awards.html
- The GitHub push tool only handles UTF-8 text files. Image files such as
  `banner.png` have to be uploaded on the GitHub website instead.
- After every push, read the repo back and verify the files landed. Never
  claim a push worked without checking.
