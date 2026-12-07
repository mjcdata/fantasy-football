# AGENTS.md

Notes for AI agents working in this repo. Build this up over time.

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
- Awards computed through: Week 12 (refresh after the final regular-season week)

## How the awards are computed

- Source: ESPN league 1024594508, per-week roster data for the current season
  (`lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/<season>/.../leagues/1024594508?view=mTeam&view=mRoster`, plus `view=mMatchup` for weekly totals).
- Use actuals only: each player's `stats` entries with `statSourceId=0`
  (1 = projections) for the week, summed over `appliedTotal` for starters
  only (exclude bench slot 20 and IR slot 21).
- Lineup efficiency = actual starter points / best possible lineup from that
  week's roster.
- Expected wins = all-play record: each week, how many of the other teams a
  team outscored, averaged across the season.
- Refresh the awards after the final regular-season week for the current
  season (see Current season above), then update the site, the README, and
  this file's "Awards computed through" line.

## ESPN API gotchas

- Never hardcode the ESPN `proTeamId` → team abbreviation map; it does not
  match the common listing. Derive it from the NFL scoreboard response
  (`site.api.espn.com/.../nfl/scoreboard`), where each competitor carries its
  ESPN team id and abbreviation.
- Pending waiver claims live on the roster entry
  (`teams[].roster.entries[].pendingTransactionIds`), not on the player. Never
  infer "no claim filed" from an unchanged roster.
- Per-week fetches return the CURRENT roster carrying that week's stats, so a
  player dropped since then is missing from past weeks (bench totals can
  undercount). Check the drop history when a past-week bench number looks off.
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
- `banner.png` — README banner image.
- `README.md` — what the repo is, the award list, and how the numbers were computed.
- `AGENTS.md` — this file.

## Pushing changes

- Keep the docs in sync: when a change affects the README or this file (a
  new feature, new season values, a changed method), update them in the same
  push.
- Hosting: GitHub Pages serves `fantasy-elite-awards.html` from the main
  branch root, so pushing an updated file publishes it automatically.
  Live URL: https://mjcdata.github.io/fantasy-football/fantasy-elite-awards.html
- The GitHub push tool only handles UTF-8 text files. Image files such as
  `banner.png` have to be uploaded on the GitHub website instead.
- After every push, read the repo back and verify the files landed. Never
  claim a push worked without checking.
