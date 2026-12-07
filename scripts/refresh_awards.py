#!/usr/bin/env python3
"""Verify completed ESPN scoring weeks and optionally render local award displays."""

import argparse
from collections import Counter, defaultdict
from typing import Optional
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

LEAGUE = 1024594508
READ_HOST = 'https://lm-api-reads.fantasy.espn.com'
VIEWS = ('mMatchup', 'mMatchupScore', 'mSettings', 'mTeam')
BENCH, IR = 20, 21
TOLERANCE = Decimal('0.01')
ROOT = Path(__file__).resolve().parents[1]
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



def endpoint(season, week):
    query = urlencode({'view': VIEWS, 'scoringPeriodId': week}, doseq=True)
    return f'{READ_HOST}/apis/v3/games/ffl/seasons/{season}/segments/0/leagues/{LEAGUE}?{query}'


def nfl_scoreboard(season, week):
    query = urlencode({'seasontype': 2, 'dates': season, 'week': week, 'limit': 100})
    return f'https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?{query}'


def nfl_byes(data, season, week):
    if (data['season']['year'], data['season']['type'], data['week']['number']) != (season, 2, week):
        raise ValueError('NFL scoreboard season or week does not match request')
    return {int(team['id']): team['abbreviation'] for team in data['week'].get('teamsOnBye', [])}


def nfl_game_log(season, player):
    return ('https://site.api.espn.com/apis/common/v3/sports/football/nfl/athletes/'
            f'{player}/gamelog?season={season}&seasontype=2')


def regular_season_events(log, season):
    ids = {str(game['eventId']) for group in log.get('seasonTypes', [])
           if group['displayName'] == f'{season} Regular Season'
           for category in group.get('categories', []) for game in category.get('events', [])}
    return {event_id: event for event_id, event in log.get('events', {}).items() if event_id in ids}


def game_log_absence(log, scoreboard, season):
    events = scoreboard.get('events', [])
    if not events or not all(event['status']['type']['completed'] for event in events):
        return False
    logged = regular_season_events(log, season)
    return bool(logged) and not logged.keys() & {event['id'] for event in events}


def weekly_actual_rows(entry, week):
    stats = entry['playerPoolEntry']['player'].get('stats', [])
    return [stat.get('appliedTotal') for stat in stats
            if (stat.get('scoringPeriodId'), stat.get('statSourceId'),
                stat.get('statSplitTypeId')) == (week, 0, 1)]


def schedule_supports_bye(scoreboard, club, season, week):
    events = scoreboard.get('events', [])
    try:
        return bool(events) and all(
            event['status']['type']['completed']
            and (event['season']['year'], event['season']['type'], event['week']['number']) == (season, 2, week)
            and event['competitions']
            and all(len(competition['competitors']) == 2 and all(
                int(side['team']['id']) != club for side in competition['competitors'])
                for competition in event['competitions'])
            for event in events
        )
    except (KeyError, TypeError, ValueError):
        return False


def bye_evidence(entry, week, season, scoreboard, byes, read_game_log):
    """Recognize corroborated zeroes only for entries with no weekly actual row."""
    player = entry['playerPoolEntry']['player']
    player_id, club = entry['playerId'], player.get('proTeamId')
    evidence = {'player': player_id, 'slot': entry['lineupSlotId'], 'nfl_team': club}
    if scoreboard is None or (club not in byes and club != 0):
        return {**evidence, 'evidence': 'unknown'}
    if club in byes:
        evidence.update(evidence='listed NFL club on bye', nfl_club=byes[club])
        if not schedule_supports_bye(scoreboard, club, season, week):
            return {**evidence, 'bye_zero_hold': 'NFL schedule incomplete or conflicts with bye listing'}
        if weekly_actual_rows(entry, week):
            return {**evidence, 'bye_zero_hold': 'ESPN returned an ambiguous weekly actual row'}
        # D/ST represents the NFL franchise itself. It cannot change clubs.
        if player.get('defaultPositionId') == 16 and player_id < 0:
            return {**evidence, 'resolution': 'confirmed bye zero', 'club_evidence': 'franchise D/ST'}
    else:
        evidence['evidence'] = 'no NFL team assigned in fantasy record'

    if not read_game_log or player_id <= 0:
        return {**evidence, 'bye_zero_hold': 'No usable NFL club confirmation'} if club else evidence
    evidence['game_log_url'] = nfl_game_log(season, player_id)
    try:
        log = read_game_log(player_id)
        if club == 0:
            return {**evidence, 'absent_from_nfl_game_log': game_log_absence(log, scoreboard, season)}
        if not game_log_absence(log, scoreboard, season):
            return {**evidence, 'bye_zero_hold': 'Week appearance or unverified season game log'}
        events = [game for game in regular_season_events(log, season).values()
                  if game.get('week') in {week - 1, week, week + 1}]
        if any(game['week'] == week for game in events):
            return {**evidence, 'bye_zero_hold': 'NFL game log reports an appearance in the bye week'}
        if any(int(game['team']['id']) != club for game in events):
            return {**evidence, 'bye_zero_hold': 'Adjacent NFL game log reports a different club'}
        if {game['week'] for game in events} != {week - 1, week + 1}:
            return {**evidence, 'bye_zero_hold': 'Same-club appearances do not bracket the bye'}
        return {**evidence, 'resolution': 'confirmed bye zero', 'club_evidence': 'same club in weeks immediately before and after',
                'adjacent_nfl_events': sorted(str(game['id']) for game in events)}
    except (OSError, KeyError, ValueError, TypeError) as error:
        return {**evidence, 'game_log_error': str(error), 'bye_zero_hold': 'NFL game log unavailable or incomplete'}


def actual(entry, week):
    rows = weekly_actual_rows(entry, week)
    if len(rows) == 1 and rows[0] is not None:
        return Decimal(str(rows[0]))
    return None


def optimal_lineup(players, slots):
    """Maximize actuals using each player once and filling every active slot."""
    scores = {0: Decimal(0)}
    for eligible, points in players:
        updated = scores.copy()
        for mask, score in scores.items():
            for index, slot in enumerate(slots):
                bit = 1 << index
                if slot in eligible and not mask & bit:
                    new_mask = mask | bit
                    updated[new_mask] = max(updated.get(new_mask, Decimal('-Infinity')),
                                            score + points)
        scores = updated
    return scores.get((1 << len(slots)) - 1)


def audit_side(side, week, limits, bench_proof, resolve_blank=None):
    official = Decimal(str(side['pointsByScoringPeriod'][str(week)]))
    entries = side.get('rosterForCurrentScoringPeriod', {}).get('entries', [])
    period_entries = side.get('rosterForMatchupPeriod', {}).get('entries', [])
    slots = Counter(entry['lineupSlotId'] for entry in entries)
    starters = []
    reserves = []
    missing = Counter()
    missing_entries = []
    eligible_assignments = True
    for entry in entries:
        slot = entry['lineupSlotId']
        player = entry['playerPoolEntry']['player']
        eligible = player.get('eligibleSlots', [])
        points = actual(entry, week)
        if points is None:
            detail = (resolve_blank(entry) if resolve_blank else
                      {'player': entry['playerId'], 'slot': slot, 'nfl_team': player.get('proTeamId')})
            missing_entries.append(detail)
            if detail.get('resolution') == 'confirmed bye zero':
                points = Decimal(0)
            else:
                missing[slot] += 1
        if slot == BENCH:
            reserves.append((eligible, points))
        elif slot != IR:
            eligible_assignments &= slot in eligible
            starters.append((slot, eligible, points, player['fullName']))
    active_slots = {slot: count for slot, count in limits.items() if slot not in (BENCH, IR)}
    ids = [entry['playerId'] for entry in entries]
    assignments = {str(entry['playerId']): entry['lineupSlotId'] for entry in entries}
    valid = (eligible_assignments and len(ids) == len(set(ids))
             and all(slot in limits and count <= limits[slot] for slot, count in slots.items()))
    delta = sum(points for _, _, points, _ in starters if points is not None) - official
    reconciled = abs(delta) <= TOLERANCE
    adjustment = Decimal(str(side.get('adjustment', 0))) != 0
    proof_matches = bench_proof is not None and assignments == bench_proof
    starter_slots_valid = valid and reconciled and not adjustment and all(
        slots[slot] == count for slot, count in active_slots.items())
    full_starters = starter_slots_valid and not any(missing[slot] for slot in active_slots)
    bench_points = None
    possible = None
    if valid and proof_matches and not missing[BENCH]:
        bench_points = sum((points for _, points in reserves), Decimal(0))
        if full_starters:
            players = [(eligible, points) for _, eligible, points, _ in starters] + reserves
            possible = optimal_lineup(players, list(Counter(active_slots).elements()))
    details = {
        'team': side['teamId'], 'slots': dict(slots), 'valid_assignments': valid,
        'matchup_period_rows': len(period_entries),
        'matchup_period_nonzero_slots': sum(e['lineupSlotId'] != 0 for e in period_entries),
        'missing_actuals_by_slot': dict(missing), 'missing_actual_entries': missing_entries,
        'starter_delta': str(delta), 'starter_slots_valid': starter_slots_valid,
        'reconciliation': 'exact' if delta == 0 else 'rounding' if reconciled else 'mismatch',
        'score_adjustment': adjustment, 'starter_actuals_complete': full_starters,
        'independent_roster_matches': proof_matches, 'bench_verified': bench_points is not None,
    }
    return {'official': official, 'starters': starters, 'bench': bench_points, 'possible': possible,
            'audit': details}


def audit_weeks(season, last_week, read, proof=None, read_nfl=None, read_game_log=None):
    games = []
    report = {'season': season, 'requested_through': last_week, 'weeks': []}
    team_names = {}
    regular_end = None
    for week in range(1, last_week + 1):
        coverage = {'week': week, 'url': endpoint(season, week), 'teams': []}
        report['weeks'].append(coverage)
        try:
            data = read(week)
            if (data['seasonId'], data['scoringPeriodId'], data['id']) != (season, week, LEAGUE):
                raise ValueError('Response season, week or league does not match request')
            roster_settings = data['settings']['rosterSettings']
            schedule = data['settings']['scheduleSettings']
            end = schedule['matchupPeriodCount']
            if regular_end is None:
                regular_end = end
                report['regular_season_end'] = end
            status = data['status']
            coverage['latest_scoring_period'] = status['latestScoringPeriod']
            coverage['current_matchup_period'] = status['currentMatchupPeriod']
            coverage['lock_settings'] = {key: roster_settings.get(key) for key in
                                         ('lineupLocktimeType', 'rosterLocktimeType')}
            if end != regular_end or week > end or schedule['matchupPeriods'].get(str(week)) != [week]:
                raise ValueError('Expected a single scoring week in the regular-season matchup')
            if week >= min(status['latestScoringPeriod'], status['currentMatchupPeriod']):
                raise ValueError('ESPN still reports this scoring or matchup period as current or future')
            teams = {team['id']: (team.get('name') or '').strip() or f"Team {team['id']}" for team in data['teams']}
            if len(teams) < 2 or (team_names and set(teams) != set(team_names)):
                raise ValueError('League team coverage changed or is incomplete')
            limits = {int(slot): count for slot, count in roster_settings['lineupSlotCounts'].items()
                      if count > 0}
            if not set(limits) - {BENCH, IR}:
                raise ValueError('No active lineup slots configured')
            matchups = [game for game in data['schedule'] if game['matchupPeriodId'] == week]
            scoreboard, byes = None, {}
            if read_nfl and any(
                actual(entry, week) is None
                for game in matchups for label in ('home', 'away')
                for entry in game[label].get('rosterForCurrentScoringPeriod', {}).get('entries', [])
            ):
                coverage['nfl_scoreboard_url'] = nfl_scoreboard(season, week)
                try:
                    response = read_nfl(week)
                    byes = nfl_byes(response, season, week)
                    scoreboard = response
                except (OSError, KeyError, ValueError, TypeError) as error:
                    coverage['nfl_scoreboard_error'] = str(error)

            def resolve_blank(entry):
                return bye_evidence(entry, week, season, scoreboard, byes, read_game_log)

            week_games = []
            seen = []
            for game in sorted(matchups, key=lambda game: game['id']):
                winner = game['winner']
                if winner not in {'HOME', 'AWAY', 'TIE'}:
                    raise ValueError(f"Matchup {game['id']} has no final result")
                sides = []
                for label in ('home', 'away'):
                    side = game[label]
                    team = side['teamId']
                    independent = (proof or {}).get(str(week), {}).get(str(team))
                    result = audit_side(side, week, limits, independent, resolve_blank)
                    details = result['audit']
                    details['matchup'] = game['id']
                    coverage['teams'].append(details)
                    result.update(team=team, week=week, win=int(winner == label.upper()), tie=int(winner == 'TIE'))
                    sides.append(result)
                    seen.append(team)
                if any(Decimal(str(game[label]['totalPoints'])) != side['official']
                       for label, side in zip(('home', 'away'), sides)):
                    raise ValueError(f"Matchup {game['id']} total differs from its weekly total")
                week_games.append(sides)
            if sorted(seen) != sorted(teams):
                raise ValueError('Expected exactly one matchup for each team')
            games.extend(week_games)
            team_names = teams
        except (OSError, KeyError, ValueError, TypeError) as error:
            coverage['error'] = str(error)
    complete = all('error' not in week for week in report['weeks'])
    report['matchup_coverage_complete'] = complete
    report['regular_season_complete'] = complete and last_week == regular_end
    details = [team for week in report['weeks'] for team in week['teams']]
    report['reconciliation_counts'] = dict(Counter(row['reconciliation'] for row in details))
    report['missing_actuals_by_slot'] = dict(Counter(
        slot for row in details for slot, count in row['missing_actuals_by_slot'].items()
        for _ in range(count)))
    evidence_counts = Counter(
        ('no NFL team assigned and absent from ESPN game log'
         if item.get('absent_from_nfl_game_log') else item.get('evidence', 'unchecked'))
        for row in details for item in row['missing_actual_entries']
        if item['slot'] not in (BENCH, IR))
    report['missing_starter_actuals_evidence'] = dict(evidence_counts)
    report['confirmed_bye_zeroes'] = dict(Counter(
        'bench' if item['slot'] == BENCH else 'IR' if item['slot'] == IR else 'starter'
        for row in details for item in row['missing_actual_entries']
        if item.get('resolution') == 'confirmed bye zero'))
    report['team_weeks_with_complete_starter_actuals'] = sum(
        row['starter_actuals_complete'] for row in details)
    report['team_weeks_with_verified_bench'] = sum(row['bench_verified'] for row in details)
    report['reconciliation_exceptions'] = [
        {'week': week['week'], **team} for week in report['weeks'] for team in week['teams']
        if team['reconciliation'] != 'exact' or team['score_adjustment']]
    return report, games, team_names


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

    luck, comebacks = [], []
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
    else:
        values['Boom or Bust'] = 'Existing calculation pending source verification'
    values['Deepest Bench'] = ranked(bench)
    values['Coach of the Year'] = ranked(coach if len(coach) == len(names) else [])
    if not complete_bench:
        for award in BENCH_AWARDS:
            values[award] = 'Historical bench coverage unverified'
    return values


def replace_block(path, start, end, body):
    original = path.read_text(encoding='utf-8')
    before, match, rest = original.partition(start)
    _, closing, after = rest.partition(end)
    if not match or not closing or original.count(start) != 1 or original.count(end) != 1:
        raise ValueError(f'Expected one generated block in {path.name}')
    return f'{before}{start}\n{body}\n{end}{after}'


def write_displays(report, values, include_results, accept_rules=False, team_names=None):
    from render_awards import render

    html, markdown = render(report, values, include_results, accept_rules, team_names)
    displays = ((ROOT / 'fantasy-elite-awards.html', html), (ROOT / 'README.md', markdown))
    updates = [(path, replace_block(path, '<!-- BEGIN AWARDS -->', '<!-- END AWARDS -->', body))
               for path, body in displays]
    for path, content in updates:
        temporary = path.with_suffix(path.suffix + '.tmp')
        temporary.write_text(content, encoding='utf-8')
        temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--season', type=int, required=True)
    parser.add_argument('--last-completed-week', type=int, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--roster-evidence', type=Path, help='Independent lock-time roster assignments')
    parser.add_argument('--write-displays', action='store_true', help='Regenerate local HTML and README')
    parser.add_argument('--accept-proposed-rules', action='store_true',
                        help='Use the README’s proposed award rules for a final local display')
    parser.add_argument('--include-results', action='store_true', help='Show checked values in local displays')
    args = parser.parse_args()
    if args.last_completed_week < 1 or not 2000 <= args.season <= 9999:
        parser.error('Provide a four-digit season and a positive completed week')
    if args.include_results and not args.write_displays:
        parser.error('--include-results requires --write-displays')
    proof = None
    if args.roster_evidence:
        evidence = json.loads(args.roster_evidence.read_text(encoding='utf-8'))
        if (evidence['season'], evidence['league']) != (args.season, LEAGUE) or not evidence['source'].strip():
            parser.error('Roster evidence must identify the season, league, and independent source')
        proof = evidence['weeks']

    def fetch(url):
        with urlopen(url, timeout=20) as response:
            return json.load(response, parse_float=Decimal)

    @lru_cache(maxsize=None)
    def read_game_log(player):
        return fetch(nfl_game_log(args.season, player))

    report, games, names = audit_weeks(
        args.season, args.last_completed_week, lambda week: fetch(endpoint(args.season, week)),
        proof, lambda week: fetch(nfl_scoreboard(args.season, week)), read_game_log)
    values = awards(report, games, names)
    report['roster_source'] = 'schedule[].home/away.rosterForCurrentScoringPeriod'
    report['independent_roster_source'] = evidence['source'] if proof is not None else None
    report['rounding_tolerance_points'] = str(TOLERANCE)
    report['award_status'] = {award: value if isinstance(value, str) else 'Verified inputs'
                              for award, value in values.items()}
    if (args.season, args.last_completed_week) == (2026, 12):
        report['award_status']['Boom or Bust'] = 'Provisional Week 12 carryover; not recalculated'
    report['awards_using_proposed_rules'] = sorted(PROPOSED_RULES)
    args.report.write_text(json.dumps(report, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    if not report['matchup_coverage_complete']:
        parser.exit(1, 'Incomplete matchup coverage. See the report for affected weeks.\n')
    if args.write_displays:
        write_displays(report, values, args.include_results, args.accept_proposed_rules, names)


if __name__ == '__main__':
    main()
