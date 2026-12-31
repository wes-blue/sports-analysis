"""The experiment for Google Sheets: formulas without tables and names, and the refresh script against ``one_tables.py``."""

import csv
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

from nflpipe import google_sheet, one_tables as tables

DATA = Path(__file__).resolve().parents[2] / "04-data" / "workbook"
SCRIPT = (Path(google_sheet.__file__).parent / "google_sheet.gs").read_text(encoding="utf-8")


class Small:
    tables = {"Games": ("Games", 1, 1, 90, ["season", "week", "team"]), "tblRules": ("My Scoring", 2, 12, 20, ["League rule", "My rule"])}
    names = {"g_cur": "Lists!$C$4", "g_list": "Lists!$A$3:INDEX(Lists!$A$3:$A$9,g_cur)", "week": "Lists!$Z$1"}


def test_formulas_are_written_out():
    r = google_sheet.Rewrite(Small)
    assert r.formula('SUMIFS(Games[week],Games[season],g_cur)&"g_cur Games[week]"') == 'SUMIFS(Games!$B$2:$B$90,Games!$A$2:$A$90,Lists!$C$4)&"g_cur Games[week]"'
    assert r.formula("COUNTA(g_list)") == "COUNTA(Lists!$A$3:INDEX(Lists!$A$3:$A$9,Lists!$C$4))"
    assert r.formula("MATCH(1,tblRules[My rule],0)") == "MATCH(1,'My Scoring'!$C$13:$C$20,0)"
    assert r.formula("INDEX(Games[[season]:[team]],1,2)&Games[[#Headers],[team]]") == "INDEX(Games!$A$2:$C$90,1,2)&Games!$C$1"
    assert r.highlight("AND(B3>g_cur,'My Tab'!$A$1=1)", "My Tab") == "AND(B3>INDIRECT(\"Lists!$C$4\"),$A$1=1)"


def test_the_script_has_the_columns_of_the_tables():
    for column in {c for t in tables.COLUMNS.values() for c in t}:
        assert re.search(rf"'(?:{column}|fp_|fpa_)'", SCRIPT) or re.search(r"_(league|rank)$", column), column


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_the_script_makes_the_same_tables(tmp_path):
    files = tables.read_files(DATA)
    count = [("passing_yards", None, None, "ALL", 0.04), ("rushing_yards", None, None, "ALL", 0.1), ("receptions", None, None, "ALL", 1.005), ("fumbles_lost_total", None, None, "ALL", -2),
             ("rushing_yards", 100, 199, "ALL", 2.5), ("fg_made", None, None, "K", 3), ("dst_sacks", None, None, "DST", 1), ("dst_points_allowed", 0, 0, "DST", 5), ("dst_points_allowed", 35, None, "DST", -3)]
    rules = [tables.Rule(s, low, high, who, n, points) for n, (s, low, high, who, points) in enumerate(count, 1)]
    head = ["Points for each ...", "My rule", "League rule", "statistic", "from", "to", "counts_for", "check_no"]
    rows = [head, *([s, points, 0, s, low, high, who, n] for n, (s, low, high, who, points) in enumerate(count, 1))]
    number = lambda v: (v - date(1899, 12, 30)).days if isinstance(v, date) else "" if v is None else v
    (tmp_path / "rules.json").write_text(json.dumps(rows))
    (tmp_path / "run.js").write_text("""
const fs = require('fs'), z = require('zlib'), [,, script, data, rules, out] = process.argv;
require('vm').runInThisContext(fs.readFileSync(script, 'utf8'));
const read = f => fs.readFileSync(data + '/' + f);
fs.writeFileSync(out, JSON.stringify(buildTables(z.gunzipSync(read('player_games.csv.gz')).toString(), read('games.csv').toString(), read('about.csv').toString(),
  readRules('My own rules', JSON.parse(fs.readFileSync(rules))))));
""")
    subprocess.run(["node", tmp_path / "run.js", Path(google_sheet.__file__).parent / "google_sheet.gs", DATA, tmp_path / "rules.json", tmp_path / "out.json"], check=True)
    got = json.loads((tmp_path / "out.json").read_text())
    for name, want in tables.build(files, rules).items():
        assert len(got[name]) == len(want), name
        for a, b in zip(got[name], want):
            for x, y in zip(a, map(number, b), strict=True):
                assert x == y or isinstance(x, (int, float)) and isinstance(y, (int, float)) and abs(x - y) < 1e-9, (name, a, b)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_a_click_during_a_refresh_shows_the_step(tmp_path):
    (tmp_path / "say.js").write_text("""
require('vm').runInThisContext(require('fs').readFileSync(process.argv[2], 'utf8'));
const s = { text: 'Step 3 of 8: writing.', start: 0, state: 'running' };
console.log(JSON.stringify([progressText(null, false, 0), progressText(s, true, 95000), progressText(s, false, 95000), progressText({ text: 'Done in 9 seconds.', state: 'done' }, false, 1),
  blockText(3, 'PlayerGames', 25000, 70978, 70000), rowsLoaded('loaded 25000|x|1', 'x|1'), rowsLoaded('loaded 25000|x|1', 'x|2'), rowsLoaded('x|1', 'x|1')]));
""")
    out = subprocess.run(["node", tmp_path / "say.js", Path(google_sheet.__file__).parent / "google_sheet.gs"], check=True, capture_output=True, text=True).stdout
    never, running, cut, done, block, same, other, whole = json.loads(out)
    assert "No refresh" in never and done == "Done in 9 seconds."
    assert "for 1 min 35 s now. Step 3 of 8: writing." in running
    assert "goes on by itself" in cut
    assert block == "Step 3 of 8: PlayerGames, 25,000 of 70,978 rows loaded (35%), after 1 min 10 s."
    assert (same, other, whole) == (25000, 0, 0)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_the_script_makes_the_workbook_files_from_the_season_files(tmp_path):
    """The published season files and the schedule, as nflverse writes it, give the same tables as ``04-data/workbook/``."""
    with (DATA / "games.csv").open(encoding="utf-8", newline="") as handle, (tmp_path / "games.csv").open("w", encoding="utf-8", newline="") as out:
        names = ["season", "game_type", "week", "gameday", "gametime", "away_team", "away_score", "home_team", "home_score", "location", "away_rest", "home_rest", "spread_line", "total_line", "roof"]
        rows = csv.DictWriter(out, names, extrasaction="ignore")
        rows.writeheader()
        for g in csv.DictReader(handle):
            old = {"LV": "OAK", "LAC": "SD", "LA": "STL"}
            rows.writerow({**g, "away_team": old.get(g["away"], g["away"]), "home_team": g["home"], "location": "Neutral" if g["neutral"] == "1" else "Home", "spread_line": g["away_spread"]})
    (tmp_path / "run.js").write_text("""
const fs = require('fs'), z = require('zlib'), [,, script, data, games] = process.argv;
require('vm').runInThisContext(fs.readFileSync(script, 'utf8'));
const read = f => fs.readFileSync(data + '/' + f), rules = [{ statistic: 'passing_yards', low: null, high: null, counts_for: 'ALL', check_no: 1, points: 0.04 }, { statistic: 'dst_sacks', low: null, high: null, counts_for: 'DST', check_no: 2, points: 1 }];
const about = readCsv(read('workbook/about.csv').toString())[1], statistics = statisticsFor(rules), rows = [];
const schedule = scheduleRows(fs.readFileSync(games, 'utf8'), 2017);
for (let s = 2026; s >= 2017; s--) if (fs.existsSync(data + '/player_week/player_week_' + s + '.csv')) rows.push(...seasonRows(read('player_week/player_week_' + s + '.csv').toString(), read('scored/scored_' + s + '.csv').toString(), statistics));
const f = threeFiles(rows, schedule, statistics, about[6], about[7]);
const got = buildTables(f.games, f.schedule, f.about, rules);
const want = buildTables(z.gunzipSync(read('workbook/player_games.csv.gz')).toString(), read('workbook/games.csv').toString(), read('workbook/about.csv').toString(), rules);
console.log(Object.keys(want).map(t => t + ' ' + want[t].length + ' ' + (JSON.stringify(got[t]) === JSON.stringify(want[t]))).join('\\n'));
""")
    out = subprocess.run(["node", tmp_path / "run.js", Path(google_sheet.__file__).parent / "google_sheet.gs", DATA.parent, tmp_path / "games.csv"], check=True, capture_output=True, text=True).stdout
    lines = out.split("\n")[:-1]
    assert len(lines) == len(tables.COLUMNS) and all(line.endswith(" true") for line in lines), out
