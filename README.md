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

<!-- BEGIN AWARDS -->
## 2026 awards · Through Week 12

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

This page preserves the original Week 12 recap. ESPN’s historical bench records may be incomplete, and the refresh counts only confirmed bye-week blanks as zero. The recap carries over its original results, including Best Offense, Performance of the Year, Coach of the Year, and Deepest Bench. Those figures were not independently verified by the refresh. The separate audit also calculated a different Unluckiest Team result.
<!-- END AWARDS -->

## Refresh locally

Python 3.9+ is sufficient. From the repository root, run:

```sh
python3 -m unittest discover -s tests
python3 scripts/refresh_awards.py --season 2026 --last-completed-week 12 --report /tmp/awards-audit.json
```

Run order: [Fetch ESPN data](scripts/fetch_espn_data.py) →
[Verify lineups](scripts/verify_weekly_lineups.py) →
[Calculate awards](scripts/calculate_awards.py) →
[Render the page](scripts/render_awards.py). Use [refresh_awards.py](scripts/refresh_awards.py)
to run the workflow. The [approved Week 12 recap](recaps/) supplies the
archived display.

The command reads public ESPN matchup records and writes a report with no
winner values. Use `--write-displays` to regenerate the self-contained HTML
and this table from the same calculation. Add `--include-results` to
display eligible results locally and also generate [awards.json](awards.json), the
small feed read by the [portfolio](https://malcolmjconnor.com/projects/fantasy-football).
The feed contains the season, cutoff week, eligible award summaries, and trophy
counts. It does not contain ESPN responses, rosters, or audit details. The
2026 Week 12 display and feed match the approved archive. Report-only runs
and runs without `--include-results` do not update the feed. Keep previews local.
Review the report, HTML, README, and feed; publish the three public files together.
Once GitHub Pages serves the new file, the portfolio reads it on page load
without a portfolio rebuild. Use Week 14 only once ESPN advances beyond it
and the regular-season inputs reconcile.

The report checks schedule IDs, completed matchups, team coverage, lineup
slots, missing actuals, and starter sums against weekly totals. It records
exact matches, deltas within one cent, and larger exceptions. A missing
player actual stays unknown unless the bye rule below corroborates a zero.
Reconciliation alone leaves unreported player actuals unresolved.
Projections and IR never enter award calculations.

Coach of the Year and Deepest Bench require independent evidence covering
every historical team roster and the applicable locks. If available, pass
`--roster-evidence path.json`. The file must contain `season`, `league`,
`source` (a description of the independently verified record), and `weeks`.
Under `weeks`, map scoring week to team ID to player ID and ESPN assigned slot.
Include starters, bench (20), and IR (21). This input is a cross-check of
membership and slots. Keep the evidence outside the repository. Missing
bench actuals still hold both awards, and incomplete starter actuals also
hold Coach of the Year. The optimizer uses actual fantasy points, one
player per active slot, and ESPN slot eligibility.

All-play uses strict outscoring, as documented. The following defaults still
need review because they can change which team or player leads an award:

| Award | Proposed default |
| --- | --- |
| Coach of the Year | Divide season actual starter points by the sum of weekly possible points, weighting each week by its possible points. |
| Comeback Team | Compare wins in equal-length halves and rank by the largest increase. Leave pending with an odd number of weeks. |
| Performance of the Year | Consider only active starters, consistent with the existing starter scoring instruction. |
| Nail-biter of the Year | Use the smallest positive point margin, excluding ties and zero-margin tiebreaks. |
| Equal award metrics | Display co-leaders without an additional tiebreak. Each shown co-leader counts in the trophy tally. |

Outside the archived Week 12 recap, the generated awards table identifies calculations that use a proposed rule. After the regular season, review these defaults before using
`--accept-proposed-rules` to enable the affected displays. The flag does not
override missing or unreconciled inputs. Other awards with equal metrics are
also displayed as provisional co-leaders pending the same review.

Boom or Bust carries over the existing 2026 Week 12 wording and result as
provisional. The refresh leaves later periods pending until the existing
calculation can be reproduced. The provisional carryover stays out of the
checked trophy tally.

### Confirmed NFL bye zeroes

An existing roster entry with no actual row can score zero when ESPN's
completed regular-season scoreboard for the requested year and week shows a
bye for the entry's NFL club. For athletes, the season-matched NFL game log
must also show the same club in the immediately preceding and following
scoring weeks and no appearance during the bye. A franchise D/ST entry is
tied to its NFL club directly. Each accepted zero carries its supporting
evidence in the report.

An explicit actual always takes precedence. Conflicting club or appearance
data, ambiguous actual rows, and incomplete schedule or game-log evidence
leave the score unknown. ESPN NFL team ID 0 and a missing game-log appearance
are also insufficient evidence for a bye zero. Bench capacity and matching
ESPN views cannot establish who occupied omitted roster slots.

## Limits

- 2025 season data is not accessible via ESPN's read API for this league, so
  there is no year-over-year comeback award here — the Comeback Team award
  above is within-season (first half vs second half).
- The public transaction view returned no historical records in sampled
  weeks. The awards refresh does not calculate a waiver-activity award.

## Files in this repo

- `fantasy-elite-awards.html` — the awards site (dark theme), self-contained.
- `banner.png` — README banner image.
- `README.md` — this file.
- `AGENTS.md` — notes for AI agents working in this repo.
