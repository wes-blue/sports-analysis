/**
 * NFL Analysis for Google Sheets: loads the data from GitHub and scores it with the rules on the tab My Scoring.
 *
 * To set it up once: Extensions > Apps Script, replace everything there with this text, save, and load the spreadsheet again.
 * Then use the menu NFL > Refresh data. The script reads three public files and writes only to this spreadsheet.
 * NFL > Show progress tells which step is running.
 *
 * @OnlyCurrentDoc
 */
var BASE = '@@BASE@@';
var RULES_SHEET = '@@RULES_SHEET@@', RULES_TABLE = '@@RULES_TABLE@@', RULES_CHOICE = '@@RULES_CHOICE@@';
var INFO = '@@INFO@@';
var SPARE = 3000;                                            // empty rows added when a sheet has become too short

// ---------------------------------------------------------------- the tables: the same steps as one_tables.py
var TOTALS = ['passing_yards', 'passing_tds', 'passing_interceptions', 'completions', 'attempts', 'rushing_yards', 'rushing_tds', 'carries', 'receptions', 'targets',
  'receiving_yards', 'receiving_tds', 'fumbles_lost_total', 'fg_made', 'fg_missed', 'pat_made', 'pat_missed', 'dst_sacks', 'dst_interceptions', 'dst_fumble_recoveries'];
var MEASURES = ['fantasy_points', 'passing_yards', 'passing_tds', 'passing_interceptions', 'completions', 'attempts', 'rushing_yards', 'rushing_tds', 'carries',
  'receptions', 'targets', 'receiving_yards', 'receiving_tds', 'fg_made', 'pat_made'];
var OFFENSE = ['QB', 'RB', 'WR', 'TE', 'K'], BUCKETS = ['qb', 'rb', 'wr', 'te', 'k', 'off', 'dst'];
var RANKED = [].concat.apply([], MEASURES.map(function (m) { return [m, m + '_league', m + '_rank']; }));
var COLUMNS = {
  PlayerGames: ['season', 'week', 'season_type', 'player_id', 'player', 'position', 'team', 'opponent', 'venue', 'fantasy_points', 'published_points'].concat(TOTALS,
    ['dst_points_allowed', 'dst_yards_allowed', 'rules_id', 'games_ago', 'built_utc']),
  PlayerSeasons: ['season', 'position', 'rank_at_position', 'players_at_position', 'player_id', 'player', 'team', 'games', 'fantasy_points', 'fantasy_points_avg',
    'best_game'].concat(TOTALS, ['rules_id', 'built_utc']),
  TeamGames: ['season', 'week', 'season_type', 'game_type', 'gameday', 'team', 'opponent', 'venue', 'games_ago', 'fp_games_ago', 'points_for', 'points_against', 'margin',
    'result', 'spread', 'margin_v_spread', 'beat_spread', 'total_line', 'total_points', 'over_under', 'rest_days', 'roof'].concat(
    BUCKETS.map(function (b) { return 'fp_' + b; }), BUCKETS.map(function (b) { return 'fpa_' + b; }), ['rules_id', 'built_utc', 'games_built_no']),
  DefenseRanks: ['key', 'season', 'setting', 'defense', 'position', 'games'].concat(RANKED, ['rules_id', 'built_utc']),
  Upcoming: ['week_no', 'game', 'kickoff', 'season', 'week', 'season_type', 'game_type', 'gameday', 'gametime', 'away', 'home', 'neutral', 'away_spread', 'home_spread',
    'total_line', 'away_rest', 'home_rest', 'roof', 'built_utc'],
  About: ['data_season', 'data_week', 'last_gameday', 'built_utc', 'player_rows', 'game_rows', 'player_built_no', 'games_built_no']
};
var TEXT = {};
['season_type', 'game_type', 'player_id', 'player', 'position', 'team', 'opponent', 'venue', 'result', 'beat_spread', 'over_under', 'roof', 'key', 'setting', 'defense', 'game',
  'kickoff', 'gametime', 'away', 'home', 'built_utc', 'rules_id', 'built_no', 'player_built_no', 'games_built_no'].forEach(function (c) { TEXT[c] = true; });
var DAY = { gameday: true, last_gameday: true };

function readCsv(text) {
  var lines = text.replace(/\r/g, '').split('\n');
  if (lines[lines.length - 1] === '') lines.pop();
  if (text.indexOf('"') < 0) return lines.map(function (l) { return l.split(','); });
  return lines.map(function (line) {
    if (line.indexOf('"') < 0) return line.split(',');
    var out = [], cell = '', open = false;
    for (var i = 0; i < line.length; i++) {
      var c = line[i];
      if (open) { if (c !== '"') cell += c; else if (line[i + 1] === '"') { cell += c; i++; } else open = false; }
      else if (c === '"') open = true;
      else if (c === ',') { out.push(cell); cell = ''; }
      else cell += c;
    }
    out.push(cell);
    return out;
  });
}

/** A date as Sheets counts it: days since 1899-12-30. */
function dayNumber(text) {
  var p = text.split('-');
  return Math.round(Date.UTC(+p[0], +p[1] - 1, +p[2]) / 86400000) + 25569;
}

function typed(text, column) {
  return text === '' ? null : TEXT[column] ? text : DAY[column] ? dayNumber(text) : Number(text);
}

function records(rows) {
  var names = rows[0];
  return rows.slice(1).map(function (r) {
    var o = {};
    names.forEach(function (n, i) { o[n] = typed(r[i], n); });
    return o;
  });
}

/** Rounds half away from zero, after removing the noise of binary numbers. */
function rounded(x, decimals) {
  var clean = String(Math.abs(Number(x.toFixed(9))));
  if (clean.indexOf('e-') >= 0) return 0;
  var n = Number(Math.round(Number(clean + 'e' + decimals)) + 'e-' + decimals);
  return x < 0 && n !== 0 ? -n : n;
}

function rulesId(rules) {
  return [function () { return 1; }, function (n) { return n; }, function (n) { return n * n; }, function (n) { return n * n * n; },
    function (n) { return Math.pow(n + 64, 5) % 99991; }].map(function (weight) {
    return String(rules.reduce(function (sum, r) { return sum + rounded(r.points * 1000000, 0) * weight(r.check_no); }, 0));
  }).join('|');
}

function compare(a, b) { return a < b ? -1 : a > b ? 1 : 0; }

function gamesScored(rows, rules) {
  var names = rows[0], at = {};
  names.forEach(function (n, i) { at[n] = i; });
  var used = rules.filter(function (r) { return r.points !== 0; });
  used.forEach(function (r) { if (!(r.statistic in at)) throw new Error('The data file has no column ' + r.statistic); });
  var plans = {}, number = rulesId(used);
  ['K', 'DST', 'OTHER'].forEach(function (group) {
    var mine = used.filter(function (r) { return r.counts_for === 'ALL' || r.counts_for === group; });
    plans[group] = {
      units: mine.filter(function (r) { return r.low === null && r.high === null; }).map(function (r) { return [at[r.statistic], r.points]; }),
      steps: mine.filter(function (r) { return r.low !== null || r.high !== null; }).map(function (r) { return [at[r.statistic], r.low, r.high, r.points]; })
    };
  });
  var keep = ['season', 'week', 'season_type', 'player_id', 'player', 'position', 'team', 'opponent', 'venue', 'published_points', 'data_season', 'built_no',
    'dst_points_allowed', 'dst_yards_allowed'].concat(TOTALS).map(function (n) { return [n, at[n]]; });
  var isText = names.map(function (n) { return !!TEXT[n]; }), allowed = names.map(function (n) { return /_allowed(_|$)/.test(n); });
  return rows.slice(1).map(function (raw) {
    var v = raw.map(function (x, i) {
      if (isText[i]) return x;
      var n = Number(x);
      return allowed[i] && n === -1 ? null : n;                // points or yards allowed that are not known yet
    });
    var position = v[at.position], plan = plans[position === 'K' || position === 'DST' ? position : 'OTHER'], total = 0, extra = 0, i, p;
    for (i = 0; i < plan.units.length; i++) { p = plan.units[i]; if (v[p[0]] !== null) total += v[p[0]] * p[1]; }
    for (i = 0; i < plan.steps.length; i++) {
      p = plan.steps[i];
      if (v[p[0]] !== null && (p[1] === null || v[p[0]] >= p[1]) && (p[2] === null || v[p[0]] <= p[2])) extra += p[3];
    }
    var row = {};
    for (i = 0; i < keep.length; i++) row[keep[i][0]] = v[keep[i][1]];
    row.fantasy_points = rounded(total + extra, 2);
    if (position === 'FB') row.position = 'RB';
    row.rules_id = number;
    row.built_utc = row.built_no;
    return row;
  });
}

function playerGames(scored) {
  var rows = scored.slice().sort(function (a, b) { return compare(a.player_id, b.player_id) || b.season - a.season || b.week - a.week; }), last = null, ago = 0;
  rows.forEach(function (r) { ago = r.player_id === last ? ago + 1 : 1; last = r.player_id; r.games_ago = ago; });
  return rows;
}

function playerSeasons(scored) {
  var groups = {}, positions = {};
  scored.forEach(function (r) { if (r.season_type === 'REG') { var k = r.season + '|' + r.player_id; (groups[k] = groups[k] || []).push(r); } });
  var rows = Object.keys(groups).map(function (k) {
    var games = groups[k], sum = function (c) { return games.reduce(function (s, g) { return s + g[c]; }, 0); }, total = rounded(sum('fantasy_points'), 2);
    var latest = games.reduce(function (a, g) { return g.week > a.week ? g : a; });
    var row = { season: games[0].season, player_id: games[0].player_id, player: games[0].player, position: games[0].position, team: latest.team, games: games.length,
      fantasy_points: total, fantasy_points_avg: rounded(total / games.length, 4), rules_id: games[0].rules_id, built_utc: games[0].built_utc,
      best_game: games.reduce(function (m, g) { return Math.max(m, g.fantasy_points); }, -Infinity) };
    TOTALS.forEach(function (t) { row[t] = sum(t); });
    var p = row.season + '|' + row.position;
    (positions[p] = positions[p] || []).push(total);
    return row;
  });
  Object.keys(positions).forEach(function (p) { positions[p].sort(function (a, b) { return b - a; }); });
  rows.forEach(function (r) { var best = positions[r.season + '|' + r.position]; r.rank_at_position = best.indexOf(r.fantasy_points) + 1; r.players_at_position = best.length; });
  return rows.sort(function (a, b) { return b.season - a.season || compare(a.position, b.position) || a.rank_at_position - b.rank_at_position || compare(a.player_id, b.player_id); });
}

function lastDay(g) {
  var n = g.last_day_no;
  return Math.round(Date.UTC(Math.floor(n / 10000), Math.floor(n / 100) % 100 - 1, n % 100) / 86400000) + 25569;
}

function teamGames(scored, schedule) {
  var found = {}, points = {}, rows = [], number = scored.length ? scored[0].rules_id : null, built = scored.length ? scored[0].built_utc : null;
  scored.forEach(function (r) { var k = r.season + '|' + r.week + '|' + r.team, by = found[k] = found[k] || {}; by[r.position] = (by[r.position] || 0) + r.fantasy_points; });
  Object.keys(found).forEach(function (k) {
    var by = found[k];
    if (!('DST' in by) || !OFFENSE.some(function (p) { return p in by; })) return;
    var row = {};
    OFFENSE.concat(['DST']).forEach(function (p) { row[p.toLowerCase()] = p in by ? rounded(by[p], 2) : 0; });
    row.off = rounded(OFFENSE.reduce(function (s, p) { return s + row[p.toLowerCase()]; }, 0), 2);
    points[k] = row;
  });
  schedule.forEach(function (g) {
    [['away', 'home', 'Away'], ['home', 'away', 'Home']].forEach(function (side) {
      var own = side[0], other = side[1], k = g.season + '|' + g.week + '|', mine = points[k + g[own]], theirs = points[k + g[other]];
      var a = g[own + '_score'], b = g[other + '_score'], spread = g[own + '_spread'], line = g.total_line, has = !!(mine && theirs), known = a !== null && b !== null;
      if (!known && !has && (g.gameday === null || g.gameday > lastDay(g))) return;                    // a coming game: it is in Upcoming
      var margin = known ? a - b : null, total = known ? a + b : null, against = known && spread !== null ? margin + spread : null;
      var row = { season: g.season, week: g.week, season_type: g.season_type, game_type: g.game_type, gameday: g.gameday, total_line: line, roof: g.roof, team: g[own],
        opponent: g[other], venue: g.neutral === 1 ? 'Neutral' : side[2], points_for: a, points_against: b, margin: margin,
        result: margin === null ? null : margin > 0 ? 'W' : margin < 0 ? 'L' : 'T', spread: spread, margin_v_spread: against,
        beat_spread: against === null ? null : against > 0 ? 'yes' : against < 0 ? 'no' : 'push', total_points: total,
        over_under: total === null || line === null ? null : total > line ? 'over' : total < line ? 'under' : 'push',
        rest_days: g[own + '_rest'], rules_id: number, built_utc: built, games_built_no: g.built_no };
      BUCKETS.forEach(function (x) { row['fp_' + x] = has ? mine[x] : null; row['fpa_' + x] = has ? theirs[x] : null; });
      rows.push(row);
    });
  });
  rows.sort(function (a, b) { return compare(a.team, b.team) || b.season - a.season || b.week - a.week; });
  var last = null, ago = 0, fantasy = 0;
  rows.forEach(function (r) {
    if (r.team !== last) { last = r.team; ago = 0; fantasy = 0; }
    ago++;
    if (r.fp_dst !== null) fantasy++;
    r.games_ago = ago;
    r.fp_games_ago = r.fp_dst !== null ? fantasy : null;
  });
  return rows;
}

function defenseRanks(scored) {
  var recent = scored.filter(function (r) { return r.season >= r.data_season - 1 && r.season_type === 'REG'; }), loaded = {}, games = {}, sums = {}, rows = [];
  if (!recent.length) return rows;
  recent.forEach(function (r) { if (r.position === 'DST') loaded[r.season + '|' + r.week + '|' + r.team] = true; });
  recent = recent.filter(function (r) { var k = r.season + '|' + r.week + '|'; return loaded[k + r.team] && loaded[k + r.opponent]; });
  if (!recent.length) return rows;
  recent.forEach(function (r) {
    var s = games[r.season] = games[r.season] || {}, d = s[r.opponent] = s[r.opponent] || {};
    d[r.week] = r.venue;
    (r.position === 'DST' ? ['DST', 'ALL'] : [r.position, 'OFF', 'ALL']).forEach(function (p) {
      var k = r.season + '|' + r.opponent + '|' + r.week + '|' + p, have = sums[k] = sums[k] || MEASURES.map(function () { return 0; });
      for (var i = 0; i < MEASURES.length; i++) have[i] += r[MEASURES[i]];
    });
  });
  var settings = [['all', function () { return true; }], ['away', function (v) { return v === 'Home'; }], ['home', function (v) { return v === 'Away'; }],
    ['last 3', function (v, ago) { return ago <= 3; }], ['last 5', function (v, ago) { return ago <= 5; }]];
  Object.keys(games).map(Number).sort(function (a, b) { return b - a; }).forEach(function (season) {
    settings.forEach(function (setting) {
      var weeks = {}, n = 0;
      Object.keys(games[season]).forEach(function (d) {
        var chosen = Object.keys(games[season][d]).map(Number).sort(function (a, b) { return b - a; }).filter(function (w, i) { return setting[1](games[season][d][w], i + 1); });
        if (chosen.length) { weeks[d] = chosen; n += chosen.length; }
      });
      var teams = Object.keys(weeks);
      ['ALL', 'DST', 'K', 'OFF', 'QB', 'RB', 'TE', 'WR'].forEach(function (position) {
        var average = {}, league = MEASURES.map(function () { return 0; });
        teams.forEach(function (d) {
          var total = MEASURES.map(function () { return 0; });
          weeks[d].forEach(function (w) { var s = sums[season + '|' + d + '|' + w + '|' + position]; if (s) for (var i = 0; i < total.length; i++) total[i] += s[i]; });
          average[d] = total.map(function (t, i) { league[i] += t; return rounded(t / weeks[d].length, 4); });
        });
        var block = teams.map(function (d) {
          var row = { key: season + '|' + setting[0] + '|' + d + '|' + position, season: season, setting: setting[0], defense: d, position: position, games: weeks[d].length,
            rules_id: recent[0].rules_id, built_utc: recent[0].built_utc };
          MEASURES.forEach(function (m, i) {
            row[m] = average[d][i];
            row[m + '_league'] = rounded(league[i] / n, 4);
            row[m + '_rank'] = 1 + teams.filter(function (o) { return average[o][i] > average[d][i]; }).length;
          });
          return row;
        });
        block.sort(function (a, b) { return a.fantasy_points_rank - b.fantasy_points_rank || compare(a.defense, b.defense); });
        rows = rows.concat(block);
      });
    });
  });
  return rows;
}

function dayText(n) {
  if (n === null) return 'date not set';
  var d = new Date((n - 25569) * 86400000);
  return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getUTCDay()] + ' ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()] + ' ' + d.getUTCDate();
}

function upcoming(schedule) {
  var rows = schedule.filter(function (g) { return (g.away_score === null || g.home_score === null) && (g.gameday === null || g.gameday > lastDay(g)); });
  var order = function (g) { return g.season * 100 + g.week; };
  var weeks = rows.map(order).filter(function (w, i, all) { return all.indexOf(w) === i; }).sort(function (a, b) { return a - b; });
  rows.forEach(function (g) {
    g.built_utc = g.built_no;
    g.week_no = weeks.indexOf(order(g)) + 1;
    g.game = (g.neutral === 1 ? g.away + ' v ' + g.home + ' (neutral)' : g.away + ' at ' + g.home) + ' · ' + dayText(g.gameday);
    g.kickoff = dayText(g.gameday);
    if (g.gametime !== null) { var t = g.gametime.split(':'), h = +t[0]; g.kickoff += ', ' + ((h + 11) % 12 + 1) + ':' + t.slice(1).join(':') + ' ' + (h < 12 ? 'am' : 'pm'); }
  });
  return rows.sort(function (a, b) { return a.week_no - b.week_no || (a.gameday || 0) - (b.gameday || 0) || compare(a.gametime || '', b.gametime || '') || compare(a.away, b.away); });
}

/** Every loaded table: its rows in the order of COLUMNS. */
function buildTables(gamesText, scheduleText, aboutText, rules) {
  var scored = gamesScored(readCsv(gamesText), rules), schedule = records(readCsv(scheduleText)), tables = {
    PlayerGames: playerGames(scored), PlayerSeasons: playerSeasons(scored), TeamGames: teamGames(scored, schedule), DefenseRanks: defenseRanks(scored),
    Upcoming: upcoming(schedule), About: records(readCsv(aboutText)) };
  Object.keys(tables).forEach(function (t) {
    tables[t] = tables[t].map(function (r) { return COLUMNS[t].map(function (c) { return r[c] === null || r[c] === undefined ? '' : r[c]; }); });
  });
  return tables;
}

/** The rules in use, from the rows of the table on My Scoring (the first row has the names of the columns). */
function readRules(choice, rows) {
  var head = rows[0].map(String), at = function (n) { return head.indexOf(n); }, own = String(choice).toLowerCase();
  if (own !== 'league rules' && own !== 'my own rules') throw new Error('My Scoring: choose "League rules" or "My own rules" in the yellow box, then refresh again.');
  var column = at(own === 'my own rules' ? 'My rule' : 'League rule'), bound = function (x) { return x === '' || x === null ? null : Number(x); };
  return rows.slice(1).filter(function (r) { return r[at('statistic')] !== '' && r[at('statistic')] !== null; }).map(function (r) {
    var points = r[column];
    if (typeof points !== 'number' || points < -100 || points > 100) throw new Error('My Scoring: the rule "' + r[at('Points for each ...')] + '" needs a number from -100 to 100. Correct it, then refresh again.');
    return { statistic: r[at('statistic')], low: bound(r[at('from')]), high: bound(r[at('to')]), counts_for: r[at('counts_for')], check_no: r[at('check_no')], points: points };
  });
}

// ---------------------------------------------------------------- Google Sheets
var BLOCK = 5000;                                            // rows written at a time; the progress is shown after each block
var LIMIT = 6;                                               // Google stops a script after so many minutes

function onOpen() {
  SpreadsheetApp.getUi().createMenu('NFL').addItem('Refresh data', 'refreshData').addItem('Show progress', 'showProgress').addToUi();
}

/** Shows a step at the bottom right and remembers it, so that a second click can show it again. */
function tell(text, start, state) {
  PropertiesService.getDocumentProperties().setProperty('NFL', JSON.stringify({ text: text, start: start, state: state || 'running' }));
  SpreadsheetApp.getActive().toast(text, 'NFL', state === 'done' ? 15 : -1);
}

function minutes(ms) {
  var s = Math.round(ms / 1000);
  return s < 60 ? s + ' seconds' : Math.floor(s / 60) + ' min ' + s % 60 + ' s';
}

/** The words for a click while a refresh is running, or for the menu Show progress. */
function progressText(saved, running, now) {
  if (!saved) return 'No refresh has been started yet. Click NFL > Refresh data.';
  if (running) return 'Still running, for ' + minutes(now - saved.start) + ' now. ' + saved.text + ' You do not need to click again.';
  if (saved.state === 'running') return 'The last refresh did not finish: Google stops a script after ' + LIMIT + ' minutes. Click NFL > Refresh data: it goes on where it stopped.';
  return saved.text;
}

function savedProgress() {
  return JSON.parse(PropertiesService.getDocumentProperties().getProperty('NFL') || 'null');
}

function showProgress() {
  var lock = LockService.getDocumentLock(), free = lock.tryLock(500);
  if (free) lock.releaseLock();
  SpreadsheetApp.getActive().toast(progressText(savedProgress(), !free, Date.now()), 'NFL', -1);
}

function refreshData() {
  var book = SpreadsheetApp.getActive(), start = Date.now(), lock = LockService.getDocumentLock();
  if (!lock.tryLock(500)) { book.toast(progressText(savedProgress(), true, start), 'NFL', -1); return; }
  try {
    tell('Step 1 of 8: loading the data from GitHub.', start);
    var sheet = book.getSheetByName(RULES_SHEET), rules = readRules(sheet.getRange(RULES_CHOICE).getValue(), sheet.getRange(RULES_TABLE).getValues());
    var stamp = '?t=' + Math.floor(Date.now() / 600000);                                               // a new address every ten minutes
    var files = UrlFetchApp.fetchAll(['player_games.csv.gz', 'games.csv', 'about.csv'].map(function (f) { return BASE + f + stamp; }));
    var games = Utilities.ungzip(files[0].getBlob().setContentType('application/x-gzip')).getDataAsString('UTF-8');
    tell('Step 2 of 8: scoring all games with your rules.', start);
    var tables = buildTables(games, files[1].getContentText('UTF-8'), files[2].getContentText('UTF-8'), rules);
    // Column C of the sheet INFO: from which data and rules a table was written. A table that is up to date is not written again,
    // so a refresh that Google stopped goes on where it was.
    var made = files[2].getContentText('UTF-8').trim().split('\n').pop().trim() + '|' + rulesId(rules.filter(function (r) { return r.points !== 0; }));
    var info = book.getSheetByName(INFO), known = info.getRange(2, 1, Object.keys(COLUMNS).length, 3).getValues(), written = 0;
    info.getRange('C1:D1').setValues([['Written from', 'Last refresh']]);
    known.forEach(function (line, i) {
      if (String(line[2]) === made) return;
      var mark = info.getRange(i + 2, 3), from = rowsDone(line[2], made), rows = tables[line[0]];
      var report = function (done) {
        tell(blockText(i + 3, line[0], done, rows.length, Date.now() - start), start);
        mark.setValue('rows ' + done + ' done|' + made);
      };
      mark.setNumberFormat('@');
      report(from);
      SpreadsheetApp.flush();
      var last = writeTable(book.getSheetByName(line[0]), line[0], rows, Number(line[1]), from, report);
      info.getRange(i + 2, 2).setValue(last);
      SpreadsheetApp.flush();
      info.getRange(i + 2, 3).setValue(made);
      written++;
    });
    info.getRange('D2').setValue(new Date());
    SpreadsheetApp.flush();
    tell(written ? 'Done in ' + minutes(Date.now() - start) + '. Google may need a little longer to recalculate the tabs.' : 'Everything is up to date already: no new data and no changed rules.', start, 'done');
  } catch (e) {
    tell('The refresh stopped: ' + e.message, start, 'stopped');
    throw e;
  } finally {
    lock.releaseLock();
  }
}

/** How many rows of a table a stopped refresh had written already, from the same data and rules. */
function rowsDone(mark, made) {
  var m = /^rows (\d+) done\|/.exec(String(mark));
  return m && String(mark).slice(m[0].length) === made ? Number(m[1]) : 0;
}

/** For example: Step 3 of 8: PlayerGames, 25,000 of 70,978 rows written (35%), after 1 min 10 s. */
function blockText(step, name, done, all, ms) {
  var comma = function (n) { return String(n).replace(/\B(?=(\d{3})+$)/g, ','); };
  return 'Step ' + step + ' of 8: ' + name + ', ' + comma(done) + ' of ' + comma(all) + ' rows written (' + Math.floor(100 * done / all) + '%), after ' + minutes(ms) + '.';
}

/** Writes the rows from row 2 on, in blocks; `from` rows are there already. The formulas read up to row `last`; rows added before that row are read too. */
function writeTable(sheet, name, rows, last, from, report) {
  var columns = COLUMNS[name], need = rows.length + 1;
  if (need > last) {
    var more = need - last + (last > 1000 ? SPARE : 50);
    sheet.insertRowsBefore(last, more);
    last += more;
    remember(name, last);
  }
  columns.forEach(function (c, i) { if (TEXT[c]) sheet.getRange(2, i + 1, last - 1, 1).setNumberFormat('@'); });          // so that "8:15" and "20261229" stay text
  for (var i = from; i < rows.length; i += BLOCK) {
    var part = rows.slice(i, i + BLOCK);
    sheet.getRange(i + 2, 1, part.length, columns.length).setValues(part);
    SpreadsheetApp.flush();                                  // really written, before it is counted
    report(i + part.length);
  }
  if (last > need) sheet.getRange(need + 1, 1, last - need, columns.length).clearContent();
  return last;
}

function remember(name, last) {
  SpreadsheetApp.getActive().getSheetByName(INFO).getRange(Object.keys(COLUMNS).indexOf(name) + 2, 2).setValue(last);
  SpreadsheetApp.flush();
}
