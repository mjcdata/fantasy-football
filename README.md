![The Fantasy Elite Invitational — Fantasy Football 2026](banner.png)

# Fantasy Football — The Fantasy Elite Invitational

Home for Malcolm's 2026 ESPN fantasy football league,
**The Fantasy Elite Invitational** (league ID 1024594508).

## What's in here

- **End-of-season awards site** — one feature of this repo. Every award
  and the numbers behind it, through Week 12:
  **[End-of-Season Awards](https://mjcdata.github.io/fantasy-football/fantasy-elite-awards.html)**
  (or open `fantasy-elite-awards.html` in this repo to view the same page
  locally). Hosted by GitHub Pages from the main branch, so pushing an
  updated file updates the live site.

## The awards (through Week 12)

| Award | Winner |
|---|---|
| Best Offense | Reigning and Defending... — 1,411.02 skill-position points |
| Best Defense | The Empire — 112.00 D/ST points |
| Best Kicker | Thunderboltz — 139.00 kicker points |
| Coach of the Year | Ronnie's Remarkable Team — 89.1% lineup efficiency |
| Luckiest Team | High Rollers — 8 wins vs 6.11 expected |
| Unluckiest Team | The Lemon Pepper Steppers — 4-8 vs 6.00 expected |
| Comeback Team | Reigning and Defending... — 2-4 first half, 5-1 second half |
| Boom or Bust | Reigning and Defending... — 86.74 one week, 197.96 the next |
| Performance of the Year | Jahmyr Gibbs — 48.2 points, Week 12 (Thanksgiving) |
| Beatdown of the Year | Reigning 197.96 def. Burners 69.90, Week 8 (128.06 margin) |
| Nail-biter of the Year | BearRillas 89.80 def. Steppers 89.30, Week 8 (0.50 points) |
| Deepest Bench | BearRillas — 738.80 bench points |
| Worst Week | Ascend with Me — 20.30 points, Week 9 |

## How the numbers were computed

- Source: ESPN league 1024594508, per-week roster data, Weeks 1–12.
- Lineup efficiency = actual starter points / best possible lineup from that
  week's roster.
- Expected wins = all-play record: each week, how many of the other 9 teams a
  team outscored, averaged across the season.
- The regular season runs through Week 14. These awards will be refreshed
  after Week 14.

## Limits

- 2025 season data is not accessible via ESPN's read API for this league, so
  there is no year-over-year comeback award here — the Comeback Team award
  above is within-season (first half vs second half).
- No transaction history is available via the API, so there is no
  waiver-activity award.

## Files in this repo

- `fantasy-elite-awards.html` — the awards site (dark theme), self-contained.
- `banner.png` — README banner image.
- `README.md` — this file.
- `AGENTS.md` — notes for AI agents working in this repo.
