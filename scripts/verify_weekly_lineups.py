"""Verify weekly ESPN lineups, scoring evidence, and roster coverage."""

from collections import Counter
from decimal import Decimal

from fetch_espn_data import LEAGUE, endpoint, nfl_game_log, nfl_scoreboard

BENCH, IR = 20, 21
TOLERANCE = Decimal('0.01')


def nfl_byes(data, season, week):
    if (data['season']['year'], data['season']['type'], data['week']['number']) != (season, 2, week):
        raise ValueError('NFL scoreboard season or week does not match request')
    return {int(team['id']): team['abbreviation'] for team in data['week'].get('teamsOnBye', [])}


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
