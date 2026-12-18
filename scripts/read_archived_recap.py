"""Read frozen award recaps without mixing historical results into calculation."""

import json
from pathlib import Path

RECAPS = Path(__file__).resolve().parents[1] / 'recaps'


def find_archived_recap(season, week):
    matches = []
    for html_path in sorted(RECAPS.glob('*-recap.html')):
        prefix = html_path.stem.removesuffix('-recap')
        feed_path = RECAPS / f'{prefix}-awards.json'
        feed = json.loads(feed_path.read_text(encoding='utf-8'))
        if (feed['season'], feed['throughWeek']) == (season, week):
            matches.append((prefix, feed))
    if len(matches) > 1:
        raise ValueError(f'More than one archived recap for season {season}, week {week}')
    return matches[0] if matches else None


def read_archived_display(season, week):
    archive = find_archived_recap(season, week)
    if archive is None:
        return None
    prefix, feed = archive
    return tuple((RECAPS / f'{prefix}-recap.{suffix}').read_text(encoding='utf-8').rstrip()
                 for suffix in ('html', 'md')) + (feed,)


def read_archived_audit_notes(season, week):
    archive = find_archived_recap(season, week)
    if archive is None:
        return {}
    prefix, _ = archive
    path = RECAPS / f'{prefix}-audit-notes.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
