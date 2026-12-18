"""Calculate award results from verified weekly lineups and scores."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

AWARDS = (
    'Best Offense', 'Best Defense', 'Best Kicker', 'Coach of the Year',
    'Luckiest Team', 'Unluckiest Team', 'Comeback Team', 'Boom or Bust',
    'Performance of the Year', 'Beatdown of the Year', 'Nail-biter of the Year',
    'Deepest Bench', 'Worst Week',
)
BENCH_AWARDS = {'Coach of the Year', 'Deepest Bench'}
PROPOSED_RULES = {'Coach of the Year', 'Comeback Team', 'Performance of the Year',
                  'Nail-biter of the Year'}


@dataclass(frozen=True)
class Candidate:
    team: Optional[int]
    name: str
    summary: str
    stat: Optional[Decimal] = None
    bars: tuple = ()
    halves: tuple = ()


def ranked(rows, high=True):
    if not rows:
        return 'Insufficient verified data'
    best = (max if high else min)(score for score, _ in rows)
    return sorted({candidate for score, candidate in rows if score == best},
                  key=lambda candidate: (candidate.summary, candidate.team or 0))


def awards(report, games, names):
    values = {}
    if not report['matchup_coverage_complete']:
        return {award: 'Incomplete matchup coverage' for award in AWARDS}
    by_team = defaultdict(list)
    by_week = defaultdict(list)
    margins = []
    for home, away in games:
        for side in (home, away):
            by_team[side['team']].append(side)
            by_week[side['week']].append(side)
        ordered = sorted((home, away), key=lambda side: (-side['win'], -side['official'], side['team']))
        first, second = ordered
        margin = abs(home['official'] - away['official'])
        matchup = f"{names[first['team']]} {first['official']:,.2f} — {names[second['team']]} {second['official']:,.2f}"
        bars = tuple((names[side['team']], side['official']) for side in ordered)
        winner = first['team'] if first['win'] else None
        margins.append((margin, Candidate(winner, matchup,
                                         f"{matchup} · Week {home['week']} · {margin:,.2f} points",
                                         margin, bars)))
    values['Beatdown of the Year'] = ranked(margins)
    values['Nail-biter of the Year'] = ranked([row for row in margins if row[0] > 0], high=False)
    best_team_score = max(side['official'] for sides in by_week.values() for side in sides)
    values['Worst Week'] = ranked([
        (side['official'], Candidate(side['team'], names[side['team']],
                                    f"{names[side['team']]} · Week {side['week']} · {side['official']:,.2f} points",
                                    side['official'], ((f"Week {side['week']}", side['official']),
                                     ('Season’s best week', best_team_score))))
        for sides in by_week.values() for side in sides], high=False)

    luck, comebacks, swings = [], [], []
    scoring = defaultdict(list)
    performances, bench, coach = [], [], []
    all_sides = [side for sides in by_week.values() for side in sides]
    complete_starters = all(side['audit']['starter_actuals_complete'] for side in all_sides)
    supported_scoring_slots = all(
        slot in {0, 2, 4, 6, 16, 17, 23}
        for side in all_sides for slot, _, _, _ in side['starters'])
    scoring_groups = {'Best Offense': {0, 2, 4, 6, 23}, 'Best Kicker': {17}, 'Best Defense': {16}}
    complete_groups = {
        award: supported_scoring_slots and all(side['audit']['starter_slots_valid'] and
            not any(slot in group and points is None for slot, _, points, _ in side['starters'])
            for side in all_sides)
        for award, group in scoring_groups.items()
    }
    complete_bench = all(side['bench'] is not None for side in all_sides)
    complete_possible = all(side['possible'] is not None for side in all_sides)
    reconciled = not any(side['audit']['reconciliation'] == 'mismatch'
                         or side['audit']['score_adjustment'] for side in all_sides)
    last_week = report['requested_through']
    for team, sides in sorted(by_team.items()):
        name = names[team]
        wins = sum(side['win'] for side in sides)
        outscored = sum(other['official'] < side['official'] for side in sides
                        for other in by_week[side['week']])
        opponents = len(names) - 1
        expected = Decimal(outscored) / opponents
        luck.append((wins * opponents - outscored,
                     Candidate(team, name, f'{name} · {wins} wins vs {expected:.2f} expected',
                               wins - expected, (('Actual wins', Decimal(wins)), ('Expected wins', expected)))))
        sides.sort(key=lambda side: side['week'])
        if reconciled and len(sides) >= 2:
            low = min(sides, key=lambda side: (side['official'], side['week']))
            high = max(sides, key=lambda side: (side['official'], side['week']))
            points_range = high['official'] - low['official']
            summary = (f"{name} · {points_range:,.2f}-point range "
                       f"({low['official']:,.2f} Week {low['week']} to "
                       f"{high['official']:,.2f} Week {high['week']})")
            swings.append((points_range, Candidate(
                team, name, summary, points_range,
                ((f"Week {low['week']} low", low['official']),
                 (f"Week {high['week']} high", high['official'])))))
        if last_week % 2 == 0:
            half = last_week // 2
            first = sum(side['win'] for side in sides[:half])
            second = wins - first
            groups = (sides[:half], sides[half:])
            halves = tuple((sum(s['win'] for s in group), sum(s['tie'] for s in group),
                            len(group)) for group in groups)
            comebacks.append((second - first, Candidate(
                team, name, f'{name} · {first} first-half wins, {second} second-half wins',
                halves=halves)))
        starters = [entry for side in sides for entry in side['starters']]
        for award, group in scoring_groups.items():
            if complete_groups[award]:
                points = sum(points for slot, _, points, _ in starters if slot in group)
                scoring[award].append((points, Candidate(team, name, f'{name} · {points:,.2f} points', points)))
        if complete_starters:
            performances.extend(
                (points, Candidate(team, f'{player} — {name}',
                                   f"{player} · Week {side['week']} · {points:,.2f} points", points,
                                   ((f"Week {side['week']}", points),)))
                for side in sides for _, _, points, player in side['starters'])
        if complete_bench and reconciled:
            points = sum(side['bench'] for side in sides)
            bench.append((points, Candidate(team, name, f'{name} · {points:,.2f} bench points', points,
                                           (('Bench pts / week', points / last_week),))))
        if complete_possible and reconciled:
            possible = sum(side['possible'] for side in sides)
            if possible > 0:
                efficiency = sum(points for side in sides for _, _, points, _ in side['starters']) / possible
                coach.append((efficiency, Candidate(team, name, f'{name} · {efficiency:.1%} lineup efficiency',
                                                  efficiency)))
    for award in scoring_groups:
        if not supported_scoring_slots:
            values[award] = 'Unsupported scoring slot configuration'
        elif not complete_groups[award]:
            values[award] = 'Incomplete or unreconciled starter actuals'
        else:
            values[award] = ranked(scoring[award])
    values['Performance of the Year'] = (ranked(performances) if complete_starters
                                        else 'Incomplete or unreconciled starter actuals')
    values['Luckiest Team'] = ranked(luck)
    values['Unluckiest Team'] = ranked(luck, high=False)
    values['Comeback Team'] = ranked(comebacks)
    if (report['season'], last_week) == (2026, 12):
        # Retain the requested Week 12 result as historical display copy, not a new calculation.
        # Keep it out of the checked trophy count until the legacy inputs can be reproduced.
        name = 'Reigning and Defending…'
        values['Boom or Bust'] = [Candidate(None, name, f'{name} · 86.74 one week, 197.96 the next',
                                           Decimal('111.22'), (('The bust', Decimal('86.74')),
                                                              ('The boom', Decimal('197.96'))))]
    elif not reconciled:
        values['Boom or Bust'] = 'Incomplete or unreconciled weekly team scores'
    elif last_week < 2:
        values['Boom or Bust'] = 'Requires at least two completed weeks'
    else:
        values['Boom or Bust'] = ranked(swings)
    values['Deepest Bench'] = ranked(bench)
    values['Coach of the Year'] = ranked(coach if len(coach) == len(names) else [])
    if not complete_bench:
        for award in BENCH_AWARDS:
            values[award] = 'Historical bench coverage unverified'
    return values
