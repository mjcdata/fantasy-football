#!/usr/bin/env python3
"""Verify completed ESPN scoring weeks and optionally render local award displays."""

import argparse
from functools import lru_cache
import json
from pathlib import Path

from calculate_awards import AWARDS, PROPOSED_RULES, awards
from fetch_espn_data import LEAGUE, endpoint, fetch, nfl_game_log, nfl_scoreboard
from render_awards import render
from verify_weekly_lineups import TOLERANCE, audit_weeks

ROOT = Path(__file__).resolve().parents[1]


def replace_block(path, start, end, body):
    original = path.read_text(encoding='utf-8')
    before, match, rest = original.partition(start)
    _, closing, after = rest.partition(end)
    if not match or not closing or original.count(start) != 1 or original.count(end) != 1:
        raise ValueError(f'Expected one generated block in {path.name}')
    return f'{before}{start}\n{body}\n{end}{after}'


def has_reviewed_final_recap(season, feed_path, finalization_path):
    if not finalization_path.is_file() or not feed_path.is_file():
        return False
    finalized = json.loads(finalization_path.read_text(encoding='utf-8'))
    if season != finalized['season']:
        return False
    feed = json.loads(feed_path.read_text(encoding='utf-8'))
    return ((feed.get('season'), feed.get('throughWeek')) == (season, finalized['throughWeek'])
            and {entry['title'] for entry in feed.get('awards', [])} == set(AWARDS))


def write_displays(report, values, include_results, accept_rules=False, team_names=None):
    feed_path = ROOT / 'awards.json'
    # Reviewed recaps can include manual decisions the renderer cannot reproduce.
    if has_reviewed_final_recap(report['season'], feed_path, ROOT / 'recaps' / 'finalized-awards.json'):
        return False

    html, markdown, public_feed = render(report, values, include_results, accept_rules, team_names)
    displays = ((ROOT / 'fantasy-elite-awards.html', html), (ROOT / 'README.md', markdown))
    updates = [(path, replace_block(path, '<!-- BEGIN AWARDS -->', '<!-- END AWARDS -->', body))
               for path, body in displays]
    if include_results:
        # Publish only the displayed award summaries and trophy counts, never the audit.
        updates.append((feed_path, json.dumps(public_feed, indent=2, ensure_ascii=False) + '\n'))
    for path, content in updates:
        temporary = path.with_suffix(path.suffix + '.tmp')
        temporary.write_text(content, encoding='utf-8')
        temporary.replace(path)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--season', type=int, required=True)
    parser.add_argument('--last-completed-week', type=int, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--roster-evidence', type=Path, help='Independent lock-time roster assignments')
    parser.add_argument('--write-displays', action='store_true', help='Regenerate local HTML and README')
    parser.add_argument('--accept-proposed-rules', action='store_true',
                        help='Use the README’s proposed award rules for a final local display')
    parser.add_argument('--include-results', action='store_true', help='Show eligible results locally and write awards.json')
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
    if args.write_displays and not write_displays(
            report, values, args.include_results, args.accept_proposed_rules, names):
        print('Audit report written. Preserved the reviewed final awards displays and feed.')


if __name__ == '__main__':
    main()
