![The Fantasy Elite Invitational — Fantasy Football 2026](banner.png)

# Fantasy Football — The Fantasy Elite Invitational

Home for Malcolm's 2026 ESPN fantasy football league,
**The Fantasy Elite Invitational** (league ID 1024594508).

## What's in here

- **End-of-season awards site** — one feature of this repo. Every award
  and the numbers behind it, through Week 14 (final regular season,
  all 13 awards final with full podiums):
  **[End-of-Season Awards](https://mjcdata.github.io/fantasy-football/fantasy-elite-awards.html)**
  (or open `fantasy-elite-awards.html` in this repo to view the same page
  locally). Hosted by GitHub Pages from the main branch, so pushing an
  updated file updates the live site.

<!-- BEGIN AWARDS -->
## 2026 awards · Through Week 14

Regular season complete. All 13 awards are final; each lists its full
podium (1st · 2nd · 3rd).

| Award | Podium |
| --- | --- |
| Best Offense | Reigning and Defending... · 1,637.34 skill points · BearRillas · 1,512.96 · The Empire · 1,475.66 |
| Best Defense | Ronnie&#x27;s Remarkable Team · 135.00 points · The Empire · 124.00 · High Rollers · 112.00 |
| Best Kicker | Thunderboltz · 150.00 points · BearRillas · 138.00 · High Rollers · 130.00 |
| Coach of the Year | Ronnie&#x27;s Remarkable Team · 89.8% lineup efficiency · Reigning and Defending... · 88.4% · BearRillas · 88.2% |
| Overachiever Award | High Rollers · 10 wins vs 7.00 expected (+3.00) · Anthony&#x27;s Awesome Team · +1.67 · Thunderboltz and Ronnie&#x27;s Remarkable Team tied · +0.78 |
| Underachiever Award | The Lemon Pepper Steppers · 4 wins vs 6.78 expected (−2.78) · Ascend with Me · −2.22 · Reigning and Defending... · −0.88 |
| Comeback Team | Thunderboltz · 3-4 → 6-1 (+3) · The Empire and Reigning and Defending... tied · 3-4 → 5-2 (+2) · no distinct 3rd |
| Boom or Bust | Reigning and Defending... · 111.22-point range (86.74 Week 1 to 197.96 Week 8) · Ascend with Me · 114.42 · The Empire · 104.00 |
| Performance of the Year | Jahmyr Gibbs (The Empire) · 48.20, Week 12 · Christian McCaffrey (The Lemon Pepper Steppers) · 46.30, Week 10 · Tetairoa McMillan (Reigning and Defending...) · 45.20, Week 4 |
| Beatdown of the Year | Reigning and Defending... 197.96 — Burners 69.90 · Week 8 · 128.06 points · High Rollers 148.98 — Ascend with Me 67.00 · Week 8 · 81.98 · Thunderboltz 133.74 — Ascend with Me 52.06 · Week 10 · 81.68 |
| Nail-biter of the Year | BearRillas 89.80 — The Lemon Pepper Steppers 89.30 · Week 8 · 0.50 points · Thunderboltz 129.96 — The Empire 129.06 · Week 8 · 0.90 · Anthony&#x27;s Awesome Team 125.58 — The Lemon Pepper Steppers 124.66 · Week 11 · 0.92 |
| Deepest Bench | BearRillas · 814.94 bench points · The Empire · 809.58 · Ascend with Me · 806.64 |
| Worst Week | Ascend with Me · Week 9 · 20.30 points · Anthony&#x27;s Awesome Team · Week 5 · 64.64 · Burners · Week 8 · 69.90 |

Boom or Bust note: Ascend with Me&#x27;s raw range (114.42) is the league&#x27;s
largest, but it hinges on the 20.30 no-show week that already wins Worst
Week, so the award stays with Reigning and Defending... by Malcolm&#x27;s
decision (Dec 15, 2026); Ascend is shown 2nd on range.
<!-- END AWARDS -->

## Refresh locally

Python 3.9+ is sufficient. From the repository root, run:

```sh
python3 -m unittest discover -s tests
python3 scripts/refresh_awards.py --season 2026 --last-completed-week 14 --report /tmp/awards-audit.json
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
2026 Week 14 display and feed were published Dec 15, 2026, after ESPN
advanced to Week 15 and all 140 team-weeks reconciled exactly; the Week 12
recap remains in `recaps/` as the approved archive. The provisional awards
from that first Week 14 publish were finalized the same day after an
independent recomputation verified the numbers, and each award now shows
its full podium (1st, 2nd, 3rd). Report-only runs
and runs without `--include-results` do not update the feed. When the published feed matches the season and cutoff in the
[reviewed recap record](recaps/finalized-awards.json), a refresh for that season
still writes the audit report but leaves the HTML, README awards block, and feed
unchanged, even with `--write-displays`. Update the record only after reviewing
and finalizing a new recap. The current record protects the 2026 Week 14 results,
including the manual Boom or Bust decision. Use the checked-in files under
`recaps/` for the archived Week 12 view. The refresh identifies archived recaps
by the season and week in each saved `*-awards.json` feed, then reads the
matching HTML, Markdown, and optional audit notes. The calculator does not
contain archived winners. Keep previews local.
Review the report, HTML, README, and feed; publish the three public files together.
Once GitHub Pages serves the new file, the portfolio reads it on page load
without a portfolio rebuild.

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

**Boom or Bust:** For a generated recap, subtract each team’s lowest completed
regular-season score from its highest. The weeks do not need to be consecutive;
the largest range wins. The award needs at least two weeks and complete,
reconciled weekly team scores. Ties follow the review rule below. The reviewed
2026 exception stays in the published recap; it is not a rule for later seasons.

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
also displayed as provisional co-leaders pending the same review. For 2026,
Malcolm reviewed and approved finalizing the awards on Dec 15, 2026,
including keeping Boom or Bust with Reigning and Defending... (see the note
under the awards table).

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
- `awards.json` — minimal published results feed consumed by the portfolio.
- `banner.png` — README banner image.
- `README.md` — this file.
- `AGENTS.md` — notes for AI agents working in this repo.
