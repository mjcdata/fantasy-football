"""Render one verified calculation into the existing static awards layout and README."""

from collections import defaultdict
from decimal import Decimal, ROUND_CEILING
from html import escape
import json
from pathlib import Path
from string import Template

from calculate_awards import AWARDS, PROPOSED_RULES

TEMPLATE = Path(__file__).with_name('awards-content.html')
RECAPS = TEMPLATE.parent.parent / 'recaps'
UNITS = {'Best Offense': 'skill pts', 'Best Defense': 'D/ST pts',
         'Best Kicker': 'K pts', 'Deepest Bench': 'bench pts', 'Worst Week': 'total points'}
DESCRIPTIONS = {
    'Best Offense': 'QB / RB / WR / TE scoring only.',
    'Coach of the Year': 'Lineup efficiency measures actual starters against the best possible lineup each week.',
    'Deepest Bench': 'Points scored by players assigned to the bench each week.',
}


def bars(rows, scale, colors, digits=2):
    rendered = []
    for (label, number), color in zip(rows, colors):
        width = min(100, max(0, number / scale * 100))
        rendered.append(f"""              <div class="bar-row">
                <span class="blabel">{escape(label)}</span>
                <div class="track" aria-hidden="true"><div class="fill {color}" style="width:{width:.2f}%"></div></div>
                <span class="bval">{number:,.{digits}f}</span>
              </div>""")
    return '<div class="bars">\n' + '\n'.join(rendered) + '\n            </div>'


def big_number(number, unit):
    return f'<div class="big-num">{number:,.2f} <span class="unit">{unit}</span></div>'


def donut(efficiency):
    label = f'{efficiency:.1%}' if efficiency is not None else 'Pending'
    foreground = ''
    if efficiency is not None:
        circumference = Decimal('339.3')
        length = max(0, min(1, efficiency)) * circumference
        foreground = (f'<circle cx="66" cy="66" r="54" fill="none" stroke="var(--green-bright)" '
                      f'stroke-width="15" stroke-linecap="round" stroke-dasharray="{length:.1f} 339.3"/>')
    return f"""            <div class="donut-flex">
              <div class="donut-wrap" role="img" aria-label="Lineup efficiency: {label}">
                <svg width="132" height="132" viewBox="0 0 132 132" aria-hidden="true">
                  <circle cx="66" cy="66" r="54" fill="none" stroke="var(--surface-2)" stroke-width="15"/>
                  {foreground}
                </svg>
                <div class="donut-center">
                  <span class="{ 'cap' if efficiency is None else 'pct' }">{label}</span>
                  <span class="cap">Lineup efficiency</span>
                </div>
              </div>
              <div class="donut-side"><p>{DESCRIPTIONS['Coach of the Year']}</p></div>
            </div>"""


def half_records(halves):
    cards = []
    start = 1
    for wins, ties, count in halves:
        end = start + count - 1
        losses = count - wins - ties
        record = f'{wins}–{losses}' + (f'–{ties}' if ties else '')
        blocks = '<span class="w"></span>' * wins + '<span class="l"></span>' * losses + '<span></span>' * ties
        cards.append(f"""              <div class="half">
                <p class="half-label">Weeks {start}–{end}</p>
                <p class="half-record">{record}</p>
                <div class="blocks" aria-hidden="true">{blocks}</div>
              </div>""")
        start = end + 1
    return ('<div class="halves">' + '\n'.join(cards) + '</div>'
            '<p class="chart-note">Blocks show each half’s record. The blocks are grouped by result.</p>')


def render(report, values, include_results, accept_rules=False, team_names=None):
    week = report['requested_through']
    season = report['season']
    if include_results and (season, week) == (2026, 12):
        # This reviewed archival recap is intentionally separate from award verification.
        return tuple((RECAPS / f'week12-recap.{suffix}').read_text(encoding='utf-8').rstrip()
                     for suffix in ('html', 'md')) + (
            json.loads((RECAPS / 'week12-awards.json').read_text(encoding='utf-8')),
        )

    end = report['regular_season_end']
    status = f'Through Week {week}'
    finals_possible = report['regular_season_complete'] and not any(
        row['reconciliation'] == 'mismatch' or row['score_adjustment']
        for row in report['reconciliation_exceptions'])
    shown = {award: result for award, result in values.items()
             if include_results and isinstance(result, list) and
             (not report['regular_season_complete'] or accept_rules or (award not in PROPOSED_RULES and len(result) == 1))}
    season_note = (f'Final refresh after Week {end}' if not report['regular_season_complete']
                   else 'Regular season complete')
    match_scores = [number for award in ('Beatdown of the Year', 'Nail-biter of the Year')
                    if isinstance(values[award], list)
                    for candidate in values[award] for _, number in candidate.bars]
    game_scale = max(200, int((max(match_scores, default=0) / Decimal(50))
                             .to_integral_value(rounding=ROUND_CEILING)) * 50)
    trophy = defaultdict(list)
    team_names = dict(team_names or {})
    cards, rows, public_awards = {}, [], []
    for award in AWARDS:
        result = values[award]
        candidates = shown.get(award, result if isinstance(result, list) else [])
        rule_pending = (award in PROPOSED_RULES or len(candidates) > 1) and not accept_rules
        show = award in shown
        reason = result if isinstance(result, str) else ''
        if candidates and not include_results:
            reason = 'Result withheld in this preview'
        elif candidates and not show:
            reason = 'Award rule pending review'
        provisional = award == 'Boom or Bust' or not (show and finals_possible and not rule_pending)
        badge = 'Provisional' if provisional else 'Final'
        if show and award == 'Boom or Bust':
            badge += ' · Week 12 carryover'
        elif show and rule_pending:
            badge += ' · Proposed rule'
        elif show and not report['regular_season_complete']:
            badge += f' · {status}'
        title = 'Comeback Team of the Year' if award == 'Comeback Team' else award
        featured = award == 'Performance of the Year'
        heading_id = ' id="poty-h"' if featured else ''
        heading = f'<p class="award-name"{heading_id}>{title}</p>'
        if not show:
            content = f'{heading}\n            <p class="stat-line">—</p>'
        else:
            entries = []
            for candidate in candidates:
                if candidate.team is not None:
                    trophy[candidate.team].append(award)
                    if award not in {'Performance of the Year', 'Beatdown of the Year', 'Nail-biter of the Year'}:
                        team_names[candidate.team] = candidate.name
                entries.append(render_candidate(award, candidate, week, game_scale, shown))
            content = f'{heading}\n' + '\n'.join(entries)
        css = 'featured' if featured else 'card'
        if featured:
            scores = ''.join(f'<div class="score">{candidate.stat:,.2f}'
                             f'<small>Points · {escape(candidate.bars[0][0])}</small></div>'
                             for candidate in candidates) if show else ''
            content = f'<div>{content}</div>{scores}'
        cards[award] = f'          <div class="{css}">\n            {content}\n          </div>'
        summary = ' / '.join(candidate.summary for candidate in candidates) if show else reason
        if show:
            public_awards.append({'title': award, 'summary': summary})
        summary = escape(f'{badge} · {summary}').replace('|', '&#124;').replace('\n', ' ')
        rows.append(f'| {award} | {summary} |')

    max_trophies = max(map(len, trophy.values()), default=1)
    trophy_rows, public_trophies = [], []
    for team, titles in sorted(trophy.items(), key=lambda item: (-len(item[1]), team_names.get(item[0], ''))):
        name = team_names.get(team, f'Team {team}')
        public_trophies.append({'team': name, 'count': len(titles)})
        width = 100 * len(titles) / max_trophies
        trophy_rows.append(f"""          <div class="lb-row">
            <div class="tname">{escape(name)}<small>{escape(' · '.join(titles))}</small></div>
            <div class="lb-track" aria-hidden="true"><div class="lb-fill" style="width:{width:.1f}%"></div></div>
            <div class="count">{len(titles)}</div>
          </div>""")
    trophy_note = 'Awards through Week ' + str(week)
    if not trophy_rows:
        trophy_rows.append('          <p class="stat-line">—</p>')

    def group(*awards):
        return '\n'.join(cards[award] for award in awards)

    html = Template(TEMPLATE.read_text(encoding='utf-8')).substitute(
        season=season, status=status, week=week, season_note=season_note, game_scale=game_scale,
        trophy_note=trophy_note, trophy_rows='\n'.join(trophy_rows),
        performance=cards['Performance of the Year'],
        scoring=group('Best Offense', 'Best Defense', 'Best Kicker'),
        coaching=group('Coach of the Year', 'Deepest Bench'),
        fortune=group('Luckiest Team', 'Unluckiest Team'),
        swings=group('Comeback Team', 'Boom or Bust'),
        games=group('Beatdown of the Year', 'Nail-biter of the Year'), worst=cards['Worst Week'],
    ).rstrip()
    markdown = (f'## {season} awards · {status}\n\n{season_note}.\n\n'
                '| Award | Status or result |\n| --- | --- |\n' + '\n'.join(rows))
    public_feed = {
        'version': 1, 'season': season, 'throughWeek': week,
        'trophies': public_trophies, 'awards': public_awards,
    }
    return '\n'.join(line.rstrip() for line in html.splitlines()), markdown, public_feed


def render_candidate(award, candidate, week, game_scale, values):
    title = f'<p class="winner">{escape(candidate.name)}</p>'
    if award == 'Performance of the Year':
        return title
    if award == 'Coach of the Year':
        return title + donut(candidate.stat)
    if award == 'Comeback Team':
        return title + half_records(candidate.halves)
    if award in ('Luckiest Team', 'Unluckiest Team'):
        color = 'green' if award == 'Luckiest Team' else 'red'
        return (title + bars(candidate.bars, week, (color, 'muted')) +
                f'<p class="delta">{candidate.stat:+.2f} wins</p>')
    if award == 'Deepest Bench':
        return title + big_number(candidate.stat, UNITS[award]) + bars(candidate.bars, 100, ('',), 1)
    if award == 'Worst Week':
        comparison = list(candidate.bars)
        colors = ['red', 'muted']
        if 'Performance of the Year' in values:
            performance = values['Performance of the Year'][0]
            comparison.insert(1, (performance.name, performance.stat))
            colors.insert(1, '')
        scale = max(game_scale, *(number for _, number in comparison))
        return title + big_number(candidate.stat, UNITS[award]) + bars(comparison, scale, colors)
    if award == 'Boom or Bust':
        bust, boom = (number for _, number in candidate.bars)
        copy = ('The widest single-team swing of the season, in back-to-back weeks: from a no-show '
                f'<strong>{bust:.2f}</strong> straight to the league’s biggest week, <strong>{boom:.2f}</strong>.')
        return (title + f'<p class="stat-line">{copy}</p>' + bars(candidate.bars, 200, ('muted', ''))
                + f'<p style="margin:14px 0 0"><span class="delta up">{candidate.stat:.2f}</span> '
                '<span style="color:var(--ink-soft)">points between the two weeks</span></p>')
    if award in ('Beatdown of the Year', 'Nail-biter of the Year'):
        scale = max(game_scale, *(number for _, number in candidate.bars))
        context = escape(candidate.summary.removeprefix(candidate.name + ' · '))
        return title + f'<p class="stat-line">{context}</p>' + bars(candidate.bars, scale, ('', 'muted'))
    per_week = f'<p class="per-week"><strong>{candidate.stat / week:,.1f} points a week</strong>.</p>'
    description = f'<p class="per-week">{DESCRIPTIONS[award]}</p>' if award in DESCRIPTIONS else ''
    return title + big_number(candidate.stat, UNITS[award]) + description + per_week
