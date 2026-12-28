"""Synthetic matchup records for the provenance and lineup checks."""

from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from calculate_awards import Candidate, awards
from fetch_espn_data import LEAGUE
import refresh_awards
import read_archived_recap
from render_awards import render
from verify_weekly_lineups import audit_side, audit_weeks, bye_evidence, optimal_lineup


def player(player_id, slot, week, points, eligible=None, source=0):
    stats = [{'scoringPeriodId': week, 'statSourceId': source,
              'statSplitTypeId': 1, 'appliedTotal': points}]
    return {'playerId': player_id, 'lineupSlotId': slot, 'playerPoolEntry': {'player': {
        'fullName': f'Player {player_id}', 'stats': stats, 'eligibleSlots': eligible or [slot],
    }}}


def side(team, week, entries, total):
    return {'teamId': team, 'totalPoints': total, 'pointsByScoringPeriod': {str(week): total},
            'rosterForCurrentScoringPeriod': {'entries': entries}}


def payload(week, current=3, total=10):
    return {
        'seasonId': 2026, 'scoringPeriodId': week, 'id': LEAGUE,
        'status': {'latestScoringPeriod': current, 'currentMatchupPeriod': current},
        'settings': {
            'rosterSettings': {'lineupSlotCounts': {'2': 1, '20': 1, '21': 1}},
            'scheduleSettings': {'matchupPeriodCount': 14, 'matchupPeriods': {str(week): [week]}},
        },
        'teams': [{'id': 1, 'name': 'Home'}, {'id': 2, 'name': 'Away'}],
        'schedule': [{
            'id': week, 'matchupPeriodId': week, 'winner': 'HOME',
            'home': side(1, week, [player(1, 2, week, 10), player(week + 2, 20, week, 20, [2]),
                                  player(7, 21, week, 100, [2])], total),
            'away': side(2, week, [player(2, 2, week, 5)], 5),
        }],
    }


def boom_or_bust_payload(week, away_scores=(140, 150, 200), mismatch=False):
    home = (80, 120, 170)[week - 1]
    away = away_scores[week - 1]
    data = payload(week, current=4)
    data['seasonId'] = 2030
    data['settings']['scheduleSettings']['matchupPeriodCount'] = 3
    data['schedule'][0].update(
        winner='HOME' if home > away else 'TIE' if home == away else 'AWAY',
        home=side(1, week, [player(1, 2, week, home - int(mismatch))], home),
        away=side(2, week, [player(2, 2, week, away)], away),
    )
    return data


class RefreshTests(unittest.TestCase):
    def test_cli_refresh_reproduces_archived_week_12_recap(self):
        repo = Path(__file__).resolve().parents[1]
        display_files = ('fantasy-elite-awards.html', 'README.md')

        def mocked_espn(url, timeout):
            parts = urlsplit(url)
            self.assertEqual(parts.netloc, 'lm-api-reads.fantasy.espn.com')
            self.assertIn('/seasons/2026/', parts.path)
            self.assertEqual(timeout, 20)
            week = int(parse_qs(parts.query)['scoringPeriodId'][0])
            return BytesIO(json.dumps(payload(week, current=13)).encode())

        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            for filename in display_files:
                shutil.copyfile(repo / filename, root / filename)
            report_path = root / 'report.json'
            argv = ['refresh_awards.py', '--season', '2026', '--last-completed-week', '12',
                    '--report', str(report_path), '--write-displays', '--include-results']
            with (patch.object(sys, 'argv', argv),
                  patch.object(refresh_awards, 'ROOT', root),
                  patch('fetch_espn_data.urlopen', side_effect=mocked_espn) as request):
                refresh_awards.main()

            self.assertEqual(request.call_count, 12)
            report = json.loads(report_path.read_text(encoding='utf-8'))
            self.assertTrue(report['matchup_coverage_complete'])
            self.assertFalse(report['regular_season_complete'])
            self.assertEqual(report['reconciliation_counts'], {'exact': 24})
            self.assertEqual(report['award_status']['Deepest Bench'], 'Historical bench coverage unverified')
            self.assertEqual(report['award_status']['Boom or Bust'],
                             'Provisional Week 12 carryover; not recalculated')
            for filename, suffix in zip(display_files, ('html', 'md')):
                expected = (repo / 'recaps' / f'week12-recap.{suffix}').read_text().rstrip()
                rendered = (root / filename).read_text().split('<!-- BEGIN AWARDS -->\n', 1)[1]
                self.assertEqual(rendered.split('\n<!-- END AWARDS -->', 1)[0], expected)
            self.assertEqual(json.loads((root / 'awards.json').read_text()),
                             json.loads((repo / 'recaps' / 'week12-awards.json').read_text()))

    def test_cli_keeps_published_final_displays_when_refreshing_2026(self):
        repo = Path(__file__).resolve().parents[1]
        files = ('fantasy-elite-awards.html', 'README.md', 'awards.json')
        published = {name: (repo / name).read_bytes() for name in files}

        for week, flags in ((14, []), (14, ['--include-results', '--accept-proposed-rules']),
                            (12, ['--include-results'])):
            with self.subTest(week=week, flags=flags), TemporaryDirectory() as sandbox:
                root = Path(sandbox)
                for name, content in published.items():
                    (root / name).write_bytes(content)
                (root / 'recaps').mkdir()
                shutil.copyfile(repo / 'recaps' / 'finalized-awards.json', root / 'recaps' / 'finalized-awards.json')
                report_path = root / 'report.json'
                argv = ['refresh_awards.py', '--season', '2026', '--last-completed-week', str(week),
                        '--report', str(report_path), '--write-displays', *flags]

                def mocked_espn(url, timeout):
                    scoring_week = int(parse_qs(urlsplit(url).query)['scoringPeriodId'][0])
                    return BytesIO(json.dumps(payload(scoring_week, current=15)).encode())

                with (patch.object(sys, 'argv', argv), patch.object(refresh_awards, 'ROOT', root),
                      patch('fetch_espn_data.urlopen', side_effect=mocked_espn)):
                    refresh_awards.main()

                report = json.loads(report_path.read_text())
                self.assertTrue(report['matchup_coverage_complete'])
                self.assertEqual(report['requested_through'], week)
                for name, content in published.items():
                    self.assertEqual((root / name).read_bytes(), content, name)

    def test_finalization_record_works_for_a_different_season_and_cutoff(self):
        repo = Path(__file__).resolve().parents[1]
        feed = json.loads((repo / 'awards.json').read_text())
        feed.update(season=2030, throughWeek=16)
        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            feed_path = root / 'awards.json'
            record = root / 'finalized-awards.json'
            feed_path.write_text(json.dumps(feed))
            self.assertFalse(refresh_awards.has_reviewed_final_recap(2030, feed_path, record))
            record.write_text(json.dumps({'season': 2030, 'throughWeek': 16}))
            self.assertTrue(refresh_awards.has_reviewed_final_recap(2030, feed_path, record))
            self.assertFalse(refresh_awards.has_reviewed_final_recap(2031, feed_path, record))

    def test_boom_or_bust_uses_the_same_status_rules_as_other_awards(self):
        for week, expected in ((1, 'Provisional'), (14, 'Final')):
            with self.subTest(week=week):
                report, games, teams = audit_weeks(2026, week, lambda w: payload(w, current=15))
                values = awards(report, games, teams)
                values['Boom or Bust'] = [Candidate(1, 'Home', 'Home · 10-point range',
                                                    Decimal('10'), (('Low', 10), ('High', 20)))]
                _, markdown, _ = render(report, values, include_results=True)
                self.assertIn(f'| Boom or Bust | {expected}', markdown)
                self.assertNotIn('Week 12 carryover', markdown)

    def test_future_boom_or_bust_is_calculated_and_published_with_nonconsecutive_weeks(self):
        repo = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            for filename in ('fantasy-elite-awards.html', 'README.md'):
                shutil.copyfile(repo / filename, root / filename)
            report_path = root / 'report.json'
            argv = ['refresh_awards.py', '--season', '2030', '--last-completed-week', '3',
                    '--report', str(report_path), '--write-displays', '--include-results']

            def mocked_espn(url, timeout):
                week = int(parse_qs(urlsplit(url).query)['scoringPeriodId'][0])
                return BytesIO(json.dumps(boom_or_bust_payload(week)).encode())

            with (patch.object(sys, 'argv', argv), patch.object(refresh_awards, 'ROOT', root),
                  patch('fetch_espn_data.urlopen', side_effect=mocked_espn)):
                refresh_awards.main()

            feed = json.loads((root / 'awards.json').read_text())
            boom = next(award for award in feed['awards'] if award['title'] == 'Boom or Bust')
            self.assertEqual(boom['summary'], 'Home · 90.00-point range (80.00 Week 1 to 170.00 Week 3)')
            self.assertIn('| Boom or Bust | Final · Home', (root / 'README.md').read_text())
            page = (root / 'fantasy-elite-awards.html').read_text()
            self.assertIn('90.00-point range (80.00 Week 1 to 170.00 Week 3)', page)
            self.assertNotIn('in back-to-back weeks', page)

    def test_boom_or_bust_can_tie_and_withholds_unverified_scores(self):
        def tie(week):
            return boom_or_bust_payload(week, away_scores=(80, 170, 100))

        report, games, teams = audit_weeks(2030, 3, tie)
        winners = awards(report, games, teams)['Boom or Bust']
        self.assertEqual({winner.name for winner in winners}, {'Home', 'Away'})
        self.assertTrue(all(winner.stat == Decimal('90') for winner in winners))

        report, games, teams = audit_weeks(2030, 1, tie)
        self.assertIn('two completed weeks', awards(report, games, teams)['Boom or Bust'])

        report, games, teams = audit_weeks(
            2030, 3, lambda week: boom_or_bust_payload(week, mismatch=(week == 2)))
        self.assertIn('unreconciled', awards(report, games, teams)['Boom or Bust'])

    def test_only_including_display_results_replaces_the_feed(self):
        repo = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            for filename in ('fantasy-elite-awards.html', 'README.md'):
                shutil.copyfile(repo / filename, root / filename)
            feed_path = root / 'awards.json'
            shutil.copyfile(repo / 'recaps' / 'week12-awards.json', feed_path)
            original = feed_path.read_bytes()

            for week in (1, 2):
                report, games, teams = audit_weeks(2026, week, payload)
                values = awards(report, games, teams)
                with patch.object(refresh_awards, 'ROOT', root):
                    refresh_awards.write_displays(report, values, False, team_names=teams)
                    self.assertEqual(feed_path.read_bytes(), original)
                    refresh_awards.write_displays(report, values, True, team_names=teams)
                current = json.loads(feed_path.read_text(encoding='utf-8'))
                self.assertEqual(current['throughWeek'], week)
                self.assertEqual(
                    next(row['summary'] for row in current['awards'] if row['title'] == 'Best Offense'),
                    values['Best Offense'][0].summary,
                )
                self.assertNotEqual(feed_path.read_bytes(), original)
                original = feed_path.read_bytes()

    def test_missing_independent_bench_holds_both_awards(self):
        report, games, teams = audit_weeks(2026, 1, payload)
        values = awards(report, games, teams)
        self.assertEqual(values['Best Offense'][0].summary, 'Home · 10.00 points')
        for award in ('Coach of the Year', 'Deepest Bench'):
            self.assertIn('Historical bench coverage unverified', values[award])

    def test_turnover_uses_each_week_and_excludes_ir(self):
        proof = {str(week): {'1': {'1': 2, str(week + 2): 20, '7': 21}, '2': {'2': 2}}
                 for week in (1, 2)}
        report, games, teams = audit_weeks(2026, 2, payload, proof)
        self.assertEqual([home['possible'] for home, _ in games], [20, 20])
        self.assertEqual(awards(report, games, teams)['Deepest Bench'][0].summary, 'Home · 40.00 bench points')
        proof['1']['1'] = proof['2']['1']
        _, games, _ = audit_weeks(2026, 2, payload, proof)
        self.assertIsNone(games[0][0]['bench'])

    def test_optimizer_accounts_for_flex_contention(self):
        players = [([2, 23], 30), ([2], 28), ([4, 23], 24), ([4], 20), ([23], 15)]
        self.assertEqual(optimal_lineup(players, [2, 4, 23]), 82)
        self.assertEqual(optimal_lineup([([2], -3)], [2]), -3)
        self.assertIsNone(optimal_lineup(players, [0, 4, 23]))

    def test_starter_mismatch_and_rounding_report(self):
        report, games, teams = audit_weeks(2026, 1, lambda week: payload(week, total=11))
        self.assertEqual(report['reconciliation_exceptions'][0]['starter_delta'], '-1')
        self.assertTrue(awards(report, games, teams)['Best Offense'].startswith('Incomplete'))
        report, _, _ = audit_weeks(2026, 1, lambda week: payload(week, total='10.01'))
        self.assertEqual(report['reconciliation_counts'], {'rounding': 1, 'exact': 1})

    def test_incomplete_week_excluded_even_with_scores_and_winner(self):
        report, games, teams = audit_weeks(2026, 2, lambda week: payload(week, current=2))
        self.assertFalse(report['matchup_coverage_complete'])
        self.assertEqual(len(games), 1)
        self.assertIn('future', report['weeks'][1]['error'])
        self.assertTrue(all(value.startswith('Incomplete')
                            for value in awards(report, games, teams).values()))

    def test_missing_actual_with_reconciled_total(self):
        entries = [player(1, 2, 1, 0, source=1), player(3, 20, 1, 0, source=1)]
        result = audit_side(side(1, 1, entries, 0), 1, {2: 1, 20: 1}, {'1': 2, '3': 20})
        self.assertEqual(result['audit']['reconciliation'], 'exact')
        self.assertFalse(result['audit']['starter_actuals_complete'])
        self.assertIsNone(result['bench'])
        self.assertIsNone(result['possible'])

    def test_starter_ineligible_in_assigned_slot(self):
        result = audit_side(side(1, 1, [player(1, 2, 1, 10, [4])], 10), 1, {2: 1}, {'1': 2})
        self.assertFalse(result['audit']['valid_assignments'])
        self.assertFalse(result['audit']['starter_actuals_complete'])

    def test_nfl_evidence_explains_missing_without_inventing_actuals(self):
        def read(week):
            data = payload(week)
            entries = data['schedule'][0]['home']['rosterForCurrentScoringPeriod']['entries']
            for entry, nfl_team in zip(entries, (9, 0, 8)):
                athlete = entry['playerPoolEntry']['player']
                athlete['proTeamId'] = nfl_team
                athlete['stats'] = []
            return data

        scoreboard = {'season': {'year': 2026, 'type': 2}, 'week': {
            'number': 1, 'teamsOnBye': [{'id': '9', 'abbreviation': 'GB'}],
        }, 'events': [{'id': 'one', 'status': {'type': {'completed': True}}}]}
        game_log = regular_season_log({'two': {}})
        report, _, _ = audit_weeks(2026, 1, read, read_nfl=lambda _: scoreboard,
                                   read_game_log=lambda _: game_log)
        self.assertEqual(report['missing_starter_actuals_evidence'], {'listed NFL club on bye': 1})
        home = report['weeks'][0]['teams'][0]
        self.assertTrue(home['missing_actual_entries'][1]['absent_from_nfl_game_log'])
        self.assertFalse(home['starter_actuals_complete'])

    def test_confirmed_bye_zero_for_starter_and_bench(self):
        starter = player(1, 2, 7, 0, source=1)
        reserve = player(2, 20, 7, 0, eligible=[2], source=1)
        for entry in (starter, reserve):
            entry['playerPoolEntry']['player']['proTeamId'] = 9

        def resolve(entry):
            return bye_evidence(entry, 7, 2026, nfl_schedule(), {9: 'GB'},
                                lambda _: bracketed_game_log())

        result = audit_side(side(1, 7, [starter, reserve], 0), 7, {2: 1, 20: 1},
                            {'1': 2, '2': 20}, resolve)
        self.assertTrue(result['audit']['starter_actuals_complete'])
        self.assertEqual(result['starters'][0][2], 0)
        self.assertEqual(result['bench'], 0)
        self.assertEqual(result['audit']['missing_actuals_by_slot'], {})
        self.assertEqual([row['resolution'] for row in result['audit']['missing_actual_entries']],
                         ['confirmed bye zero', 'confirmed bye zero'])

    def test_uncorroborated_bye_stays_unknown(self):
        entry = player(1, 2, 7, 12, source=1)
        entry['playerPoolEntry']['player']['proTeamId'] = 9
        for scoreboard, log in ((None, bracketed_game_log()),
                                (nfl_schedule(), {'events': {}}),
                                (nfl_schedule(season=2025), bracketed_game_log())):
            evidence = bye_evidence(entry, 7, 2026, scoreboard, {9: 'GB'}, lambda _: log)
            self.assertNotIn('resolution', evidence)

    def test_conflicting_week_appearance_or_team_stays_unknown(self):
        entry = player(1, 2, 7, 0, source=1)
        entry['playerPoolEntry']['player']['proTeamId'] = 9
        events = bracketed_game_log()['events']
        events['current'] = {'id': 'current', 'week': 7, 'team': {'id': 9}}
        conflicting_week = regular_season_log(events)
        for scoreboard, log in ((nfl_schedule(), conflicting_week),
                                (nfl_schedule(), bracketed_game_log(next_team=8)),
                                (nfl_schedule(home_team=9), bracketed_game_log())):
            evidence = bye_evidence(entry, 7, 2026, scoreboard, {9: 'GB'}, lambda _: log)
            self.assertNotIn('resolution', evidence)
            self.assertIn('bye_zero_hold', evidence)

    def test_explicit_actual_never_calls_bye_resolver(self):
        entry = player(1, 2, 7, 6)
        resolver = Mock(return_value={'resolution': 'confirmed bye zero'})
        result = audit_side(side(1, 7, [entry], 6), 7, {2: 1}, {'1': 2}, resolver)
        resolver.assert_not_called()
        self.assertEqual(result['starters'][0][2], 6)
        self.assertEqual(result['audit']['missing_actual_entries'], [])

    def test_defense_bye_resolves_without_an_athlete_game_log(self):
        entry = player(-16009, 16, 7, 0, source=1)
        entry['playerPoolEntry']['player'].update(proTeamId=9, defaultPositionId=16)
        resolver = Mock()
        evidence = bye_evidence(entry, 7, 2026, nfl_schedule(), {9: 'GB'}, resolver)
        resolver.assert_not_called()
        self.assertEqual(evidence['resolution'], 'confirmed bye zero')
        self.assertEqual(evidence['club_evidence'], 'franchise D/ST')

    def test_missing_offense_actual_holds_only_dependent_scoring_titles(self):
        def read(week):
            data = payload(week)
            data['settings']['rosterSettings']['lineupSlotCounts'] = {'0': 1, '16': 1, '17': 1}
            game = data['schedule'][0]
            game['home'] = side(1, week, [player(1, 0, week, 0, source=1), player(3, 16, week, 7),
                                          player(4, 17, week, 5)], 12)
            game['away'] = side(2, week, [player(2, 0, week, 3), player(5, 16, week, 2),
                                          player(6, 17, week, 4)], 9)
            return data

        report, games, teams = audit_weeks(2026, 1, read)
        values = awards(report, games, teams)
        self.assertEqual(values['Best Defense'][0].summary, 'Home · 7.00 points')
        self.assertEqual(values['Best Kicker'][0].summary, 'Home · 5.00 points')
        for award in ('Best Offense', 'Performance of the Year'):
            self.assertIn('Incomplete', values[award])

    def test_week_12_renders_archive_without_changing_the_calculation(self):
        report, games, teams = audit_weeks(2026, 12, lambda week: payload(week, current=13))
        values = awards(report, games, teams)
        html, readme, feed = render(report, values, True, team_names=teams)
        self.assertEqual({winner.name for winner in values['Boom or Bust']}, {'Home', 'Away'})
        self.assertIn('Reigning and Defending...', next(award['summary']
                      for award in feed['awards'] if award['title'] == 'Boom or Bust'))
        self.assertNotIn('Week 12 carryover', html)
        self.assertIn("Ronnie's Remarkable Team", html)
        self.assertIn('Jahmyr Gibbs', html)
        self.assertIn('48.2', html)
        self.assertIn('1,411.02', html)
        self.assertIn('Lemon Pepper Steppers', html)
        self.assertNotIn('Provisional', html)
        self.assertNotIn('Final for this Week 12 recap', html)
        self.assertEqual(html.count('class="award-name"'), 13)
        self.assertIn('738.80', html)
        self.assertNotIn('historical bench records', html)
        self.assertIn('historical bench records may be incomplete', readme)
        self.assertIn('The widest single-team swing of the season, in back-to-back weeks', html)
        self.assertIn('86.74 one week, 197.96 the next', readme)

    def test_archived_recap_is_discovered_from_feed_metadata(self):
        with TemporaryDirectory() as sandbox:
            root = Path(sandbox)
            feed = {'season': 2031, 'throughWeek': 5, 'awards': []}
            (root / 'different-awards.json').write_text(json.dumps(feed))
            (root / 'different-recap.html').write_text('Archived HTML')
            (root / 'different-recap.md').write_text('Archived Markdown')
            notes = {'Boom or Bust': 'Archived audit note'}
            (root / 'different-audit-notes.json').write_text(json.dumps(notes))

            with patch.object(read_archived_recap, 'RECAPS', root):
                self.assertEqual(read_archived_recap.read_archived_display(2031, 5),
                                 ('Archived HTML', 'Archived Markdown', feed))
                self.assertEqual(read_archived_recap.read_archived_audit_notes(2031, 5), notes)
                self.assertIsNone(read_archived_recap.read_archived_display(2031, 6))
                self.assertEqual(read_archived_recap.read_archived_audit_notes(2031, 6), {})

    def test_overachievement_award_names_across_generated_and_saved_displays(self):
        report, games, teams = audit_weeks(2026, 2, payload)
        values = awards(report, games, teams)
        html, readme, _ = render(report, values, True, team_names=teams)
        expected = {'Overachiever Award', 'Underachiever Award'}
        self.assertTrue(expected.issubset(values))
        for title in expected:
            self.assertIn(f'class="award-name">{title}</p>', html)
            self.assertIn(f'| {title} |', readme)
        root = Path(__file__).resolve().parents[1]
        for path in ('awards.json', 'recaps/week12-awards.json'):
            feed = json.loads((root / path).read_text())
            titles = {award['title'] for award in feed['awards']}
            self.assertTrue(expected.issubset(titles))
            self.assertEqual(len(titles), 13)

    def test_render_preserves_sections_and_withholds_unknown_results(self):
        report, games, teams = audit_weeks(2026, 2, payload)
        values = awards(report, games, teams)
        html, readme, feed = render(report, values, True, team_names=teams)
        for section in ('lb-h', 'poty-h', 'scoring-h', 'coach-h', 'luck-h', 'swing-h', 'games-h', 'worst-h'):
            self.assertIn(f'id="{section}"', html)
        self.assertIn('Through Week 2', html)
        self.assertNotIn('Provisional', html)
        self.assertNotIn('Final for this Week 12 recap', html)
        self.assertIn('Historical bench coverage unverified', readme)
        self.assertIn('stroke-dasharray', donut_for_verified_coaching())
        self.assertIn('class="bar-row"', html)
        self.assertIn('class="half-record"', html)
        self.assertIn(values['Best Offense'][0].summary, readme)
        hidden, _, hidden_feed = render(report, values, False)
        self.assertNotIn('>Home<', hidden)
        self.assertEqual(hidden_feed['awards'], [])
        self.assertEqual(set(feed), {'version', 'season', 'throughWeek', 'trophies', 'awards'})
        self.assertEqual(feed['throughWeek'], 2)
        titles = {row['title'] for row in feed['awards']}
        self.assertIn('Best Offense', titles)
        self.assertNotIn('Deepest Bench', titles)
        self.assertNotIn('Coach of the Year', titles)

    def test_final_season_requires_review_before_showing_proposed_rules(self):
        def read(week):
            data = payload(week)
            data['schedule'][0]['away'] = side(2, week, [player(2, 2, week, 4 + week)], 4 + week)
            return data

        report, games, teams = audit_weeks(2026, 2, read)
        report['regular_season_complete'] = True
        values = awards(report, games, teams)
        html, _, feed = render(report, values, True)
        self.assertNotIn('Player 1 — Home', html)
        reviewed, _, reviewed_feed = render(report, values, True, accept_rules=True)
        self.assertIn('Player 1 — Home', reviewed)
        self.assertNotIn('Performance of the Year', {row['title'] for row in feed['awards']})
        self.assertIn('Performance of the Year', {row['title'] for row in reviewed_feed['awards']})


def nfl_schedule(home_team=8, season=2026):
    return {'events': [{
        'id': 'current', 'season': {'year': season, 'type': 2}, 'week': {'number': 7},
        'status': {'type': {'completed': True}},
        'competitions': [{'competitors': [{'team': {'id': home_team}}, {'team': {'id': 10}}]}],
    }]}


def regular_season_log(events):
    return {'seasonTypes': [{'displayName': '2026 Regular Season', 'categories': [
        {'events': [{'eventId': event_id} for event_id in events]},
    ]}], 'events': events}


def bracketed_game_log(next_team=9):
    return regular_season_log({
        'before': {'id': 'before', 'week': 6, 'team': {'id': 9}},
        'after': {'id': 'after', 'week': 8, 'team': {'id': next_team}},
    })


def donut_for_verified_coaching():
    proof = {str(week): {'1': {'1': 2, str(week + 2): 20, '7': 21}, '2': {'2': 2}}
             for week in (1, 2)}
    report, games, teams = audit_weeks(2026, 2, payload, proof)
    return render(report, awards(report, games, teams), True)[0]


if __name__ == '__main__':
    unittest.main()
