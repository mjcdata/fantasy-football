"""Build ESPN request URLs and read public data."""

from decimal import Decimal
import json
from urllib.parse import urlencode
from urllib.request import urlopen

LEAGUE = 1024594508
READ_HOST = 'https://lm-api-reads.fantasy.espn.com'
VIEWS = ('mMatchup', 'mMatchupScore', 'mSettings', 'mTeam')


def endpoint(season, week):
    query = urlencode({'view': VIEWS, 'scoringPeriodId': week}, doseq=True)
    return f'{READ_HOST}/apis/v3/games/ffl/seasons/{season}/segments/0/leagues/{LEAGUE}?{query}'


def nfl_scoreboard(season, week):
    query = urlencode({'seasontype': 2, 'dates': season, 'week': week, 'limit': 100})
    return f'https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?{query}'


def nfl_game_log(season, player):
    return ('https://site.api.espn.com/apis/common/v3/sports/football/nfl/athletes/'
            f'{player}/gamelog?season={season}&seasontype=2')


def fetch(url):
    with urlopen(url, timeout=20) as response:
        return json.load(response, parse_float=Decimal)
