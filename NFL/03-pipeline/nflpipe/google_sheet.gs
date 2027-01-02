/**
 * NFL Analysis for Google Sheets: loads the data from GitHub and scores it with the rules on the tab My Scoring.
 *
 * To set it up once: Extensions > Apps Script, replace everything there with this text, save, and load the spreadsheet again.
 * Then use the menu NFL > Refresh data. The script reads public files and writes only to this spreadsheet.
 * NFL > Show progress tells which step is running. A refresh that takes more than one run goes on by itself.
 *
 * @OnlyCurrentDoc
 */
var BASE = '@@BASE@@';                                     // the files that the main project publishes
var SCHEDULE = 'https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv';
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
function buildTables(games, scheduled, about, rules) {
  var rowsOf = function (x) { return typeof x === 'string' ? readCsv(x) : x; };
  var scored = gamesScored(rowsOf(games), rules), schedule = records(rowsOf(scheduled)), tables = {
    PlayerGames: playerGames(scored), PlayerSeasons: playerSeasons(scored), TeamGames: teamGames(scored, schedule), DefenseRanks: defenseRanks(scored),
    Upcoming: upcoming(schedule), About: records(rowsOf(about)) };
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

// ---------------------------------------------------------------- from the published season files: the same steps as workbook_data.py
var CODES = { OAK: 'LV', SD: 'LAC', STL: 'LA' }, ROUNDS = ['REG', 'WC', 'DIV', 'CON', 'SB'];
var GROUPS = ['QB', 'RB', 'WR', 'TE', 'DST'];                 // no individual defenders; kickers are found by their position

function digits(moment) { return String(moment).replace(/\D/g, ''); }

/** The statistics that the tables and the rules need. */
function statisticsFor(rules) {
  return rules.map(function (r) { return r.statistic; }).concat(TOTALS, MEASURES.slice(1), ['dst_points_allowed', 'dst_yards_allowed'])
    .filter(function (m, i, all) { return all.indexOf(m) === i; });
}

/** The schedule from `first` on, one text row for every game: season, week, ... roof. */
function scheduleRows(text, first) {
  var rows = readCsv(text), at = {}, number = function (x) { x = x.trim(); return x === '' || isNaN(Number(x)) ? '' : String(Number(x)); };
  rows[0].forEach(function (n, i) { at[n] = i; });
  var team = function (x) { x = x.trim(); return CODES[x] || x; };
  return rows.slice(1).filter(function (g) { return number(g[at.season]) !== '' && number(g[at.week]) !== '' && Number(g[at.season]) >= first && ROUNDS.indexOf(g[at.game_type]) >= 0; })
    .map(function (g) {
      var a = number(g[at.away_score]), h = number(g[at.home_score]), line = number(g[at.spread_line]);
      if (a === '' || h === '') a = h = '';
      return [number(g[at.season]), number(g[at.week]), g[at.game_type] === 'REG' ? 'REG' : 'POST', g[at.game_type], g[at.gameday].trim(), g[at.gametime].trim(),
        team(g[at.away_team]), team(g[at.home_team]), g[at.location].trim() === 'Neutral' ? '1' : '0', a, h, number(g[at.away_rest]), number(g[at.home_rest]),
        line, line === '' ? '' : String(0 - Number(line)), number(g[at.total_line]), g[at.roof].trim()];
    }).sort(function (x, y) { return x[0] - y[0] || x[1] - y[1] || compare(x[4], y[4]) || compare(x[5], y[5]) || compare(x[6], y[6]) || compare(x[7], y[7]); });
}

/** The kept rows of one season, newest week first: season, week, season_type, player_id, player, position, team, opponent, statistics ..., points. */
function seasonRows(playersText, scoredText, statistics) {
  var players = readCsv(playersText), scores = readCsv(scoredText), head = players[0], scoreHead = scores[0], keys = ['season', 'week', 'season_type', 'player_id'];
  var place = function (names, list) { return list.map(function (n) { var i = names.indexOf(n); if (i < 0) throw new Error('The data files have no column ' + n); return i; }); };
  var who = place(head, keys.concat(['player_display_name', 'position', 'team', 'opponent_team'])), what = place(head, statistics);
  var group = place(head, ['position_group'])[0], key = place(scoreHead, keys), points = place(scoreHead, ['FF_ESPN_League'])[0], out = [];
  if (players.length !== scores.length) throw new Error('GitHub is still delivering the new files, try again');
  for (var i = 1; i < players.length; i++) {
    var p = players[i], q = scores[i], position = p[who[5]];
    for (var k = 0; k < 4; k++) if (p[who[k]] !== q[key[k]]) throw new Error('GitHub is still delivering the new files, try again');
    if (GROUPS.indexOf(p[group]) < 0 && position !== 'K') continue;
    var row = [];
    for (k = 0; k < who.length; k++) row.push(p[who[k]]);
    for (k = 0; k < what.length; k++) row.push(p[what[k]] || (position === 'DST' && statistics[k].indexOf('_allowed') >= 0 ? '-1' : '0'));
    row.push(q[points]);
    out.push(row);
  }
  return out.sort(function (x, y) { return y[1] - x[1]; });
}

/** The three tables that buildTables reads. `rows`: all seasons, newest first. The two numbers tell from which files they were made. */
function threeFiles(rows, schedule, statistics, playersBuilt, gamesBuilt) {
  var where = {}, last = ['0', '0', ''];
  schedule.forEach(function (g) {
    where[g[0] + '|' + g[1] + '|' + g[6]] = [g[7], g[8] === '1' ? 'Neutral' : 'Away', g[4]];
    where[g[0] + '|' + g[1] + '|' + g[7]] = [g[6], g[8] === '1' ? 'Neutral' : 'Home', g[4]];
  });
  rows.forEach(function (r) {
    var game = where[r[0] + '|' + r[1] + '|' + r[6]];
    if (!game || game[0] !== r[7]) throw new Error('The schedule has no game ' + r[6] + ' against ' + r[7] + ' in ' + r[0] + ' week ' + r[1]);
    if ((r[0] - last[0] || r[1] - last[1] || compare(game[2], last[2])) > 0) last = [r[0], r[1], game[2]];
  });
  var newest = playersBuilt > gamesBuilt ? playersBuilt : gamesBuilt, moment = newest.replace(/(....)(..)(..)(..)(..)(..)/, '$1-$2-$3T$4:$5:$6Z');
  return {
    games: [['season', 'week', 'season_type', 'player_id', 'player', 'position', 'team', 'opponent', 'venue'].concat(statistics, ['published_points', 'data_season', 'built_no'])].concat(
      rows.map(function (r) { return r.slice(0, 8).concat([where[r[0] + '|' + r[1] + '|' + r[6]][1]], r.slice(8), [last[0], playersBuilt]); })),
    schedule: [['season', 'week', 'season_type', 'game_type', 'gameday', 'gametime', 'away', 'home', 'neutral', 'away_score', 'home_score', 'away_rest', 'home_rest', 'away_spread',
      'home_spread', 'total_line', 'roof', 'last_day_no', 'built_no']].concat(schedule.map(function (g) { return g.concat([digits(last[2]), gamesBuilt]); })),
    about: [['data_season', 'data_week', 'last_gameday', 'built_utc', 'player_rows', 'game_rows', 'player_built_no', 'games_built_no'],
      [last[0], last[1], last[2], moment, String(rows.length), String(schedule.length), playersBuilt, gamesBuilt]]
  };
}

/** A short mark of a text or of rows: another content has another mark. */
function markOf(rows) {
  var a = 5381, b = 52711, n = 0, add = function (text) {
    for (var i = 0; i < text.length; i++) { var c = text.charCodeAt(i); a = Math.imul(a, 33) ^ c; b = Math.imul(b, 31) + c | 0; }
    n += text.length;
  };
  if (typeof rows === 'string') add(rows); else rows.forEach(function (r) { add(r.join('\t') + '\n'); });
  return [n, a >>> 0, b >>> 0].join('-');
}

// ---------------------------------------------------------------- Google Sheets
// Google stops every run after 6 minutes. So a refresh works in runs: a run ends by itself in time and the next one starts about a
// minute later. New rows are first written to the sheet STAGE, which no formula reads, and then copied to their table in one go:
// otherwise all tabs are calculated again after every block of rows.
var STAGE = 'Sheet loading';
var BLOCK = 5000;                                            // rows written at a time; the progress is shown after each block
var MINUTE = 60000, PAUSE = 4.5 * MINUTE, COPY = 3 * MINUTE; // no new block after PAUSE; no copy of a table starts after COPY
var RUNS = 15;                                               // so that a refresh that cannot finish does not start for ever

function onOpen() {
  SpreadsheetApp.getUi().createMenu('NFL').addItem('Refresh data', 'refreshData').addItem('Show progress', 'showProgress').addSeparator()
    .addItem('Follow GitHub by itself: on', 'followOn').addItem('Follow GitHub by itself: off', 'followOff').addToUi();
}

function refreshData() { refresh(1); }

/** Started by the clock every 15 minutes: reads one small file and refreshes only when GitHub has newer data. */
function followGitHub() {
  var saved = savedProgress(), now = Date.now();
  if (saved && saved.state === 'paused' && now - saved.start < 30 * MINUTE) return;                    // a refresh is under way
  if (saved && saved.state === 'running' && now - saved.start < 30 * MINUTE) return;
  if (saved && saved.state === 'stopped' && now - saved.start < 360 * MINUTE) return;                  // it failed: not again at once
  var published;
  try { published = keyValues(fetchTexts(['status.csv?t=' + now])[0]).generated_utc; } catch (e) { return; }                      // no answer: again in 15 minutes
  if (!published) return;
  remembered('NFL look', now);
  if ((remembered('NFL done') || {}).data !== published) refresh(1);                                   // changed rules alone wait for a click
}

/** The texts of files of the main project. */
function fetchTexts(names) {
  return UrlFetchApp.fetchAll(names.map(function (f) { return BASE + f; })).map(function (r) { return r.getContentText('UTF-8'); });
}

/** Reads something kept with this spreadsheet, or keeps it. */
function remembered(name, value) {
  var kept = PropertiesService.getDocumentProperties();
  if (value !== undefined) kept.setProperty(name, JSON.stringify(value));
  return JSON.parse(kept.getProperty(name) || 'null');
}

function keyValues(text) {
  var o = {};
  readCsv(text).forEach(function (r) { o[r[0]] = r[1]; });
  return o;
}

/** Is this the file that the main project lists? GitHub can hand out an older copy for some minutes after a change. */
function checkCopy(text, listed) {
  var sum = Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, text, Utilities.Charset.UTF_8).map(function (x) { return ((x + 256) % 256 + 256).toString(16).slice(1); }).join('');
  if (sum !== listed) throw new Error('GitHub is still delivering the new files, try again');
}

function dailyRefresh() { followGitHub(); }                  // a clock set by an earlier version of this script


/** Started by the clock, after a run that ended before everything was written. */
function continueRefresh() {
  var saved = savedProgress();
  if (saved && (saved.state === 'running' || saved.state === 'paused')) refresh((saved.run || 1) + 1); else stopClock('continueRefresh');
}

function followOn() {
  stopClock('dailyRefresh');
  stopClock('followGitHub');
  ScriptApp.newTrigger('followGitHub').timeBased().everyMinutes(15).create();
  SpreadsheetApp.getActive().toast('On: GitHub is checked every 15 minutes, and new data is loaded when there is any, also when this spreadsheet is closed.', 'NFL', 15);
}

function followOff() {
  stopClock('dailyRefresh');
  stopClock('followGitHub');
  SpreadsheetApp.getActive().toast('Off: data is loaded only when you click NFL > Refresh data.', 'NFL', 15);
}

function stopClock(name) {
  ScriptApp.getProjectTriggers().forEach(function (t) { if (t.getHandlerFunction() === name) ScriptApp.deleteTrigger(t); });
}

/** The next run starts after so many milliseconds; it takes the place of a next run that was planned before. */
function nextRun(ms) {
  stopClock('continueRefresh');
  ScriptApp.newTrigger('continueRefresh').timeBased().after(ms).create();
}

/** Shows a step at the bottom right and remembers it, so that a second click can show it again. */
function tell(text, start, state, run) {
  PropertiesService.getDocumentProperties().setProperty('NFL', JSON.stringify({ text: text, start: start, state: state || 'running', run: run || 1 }));
  SpreadsheetApp.getActive().toast(text, 'NFL', state === 'done' ? 15 : -1);
}

function minutes(ms) {
  var s = Math.round(ms / 1000);
  if (s >= 3600) return Math.floor(s / 3600) + ' h ' + Math.floor(s % 3600 / 60) + ' min';
  return s < 60 ? s + ' seconds' : Math.floor(s / 60) + ' min ' + s % 60 + ' s';
}

/** The words for a click while a refresh is running, or for the menu Show progress. */
function progressText(saved, running, now) {
  if (!saved) return 'No refresh has been started yet. Click NFL > Refresh data.';
  if (running) return 'Still running, for ' + minutes(now - saved.start) + ' now. ' + saved.text + ' You do not need to click again.';
  if (saved.state === 'running') return 'Google stopped the last run. The refresh goes on by itself within about 10 minutes, or at once when you click NFL > Refresh data. Last step: ' + saved.text;
  return saved.text;
}

function savedProgress() {
  return remembered('NFL');
}

function showProgress() {
  var lock = LockService.getDocumentLock(), free = lock.tryLock(500);
  if (free) lock.releaseLock();
  var look = remembered('NFL look');
  SpreadsheetApp.getActive().toast(progressText(savedProgress(), !free, Date.now()) + (look ? ' GitHub was last checked ' + minutes(Date.now() - look) + ' ago.' : ''), 'NFL', -1);
}

function refresh(run) {
  var book = SpreadsheetApp.getActive(), start = Date.now(), lock = LockService.getDocumentLock();
  if (!lock.tryLock(500)) { book.toast(progressText(savedProgress(), true, start), 'NFL', -1); return; }
  var say = function (text, state) { tell((run > 1 && !state ? 'Run ' + run + '. ' : '') + text, start, state, run); };
  try {
    if (run > RUNS) { stopClock('continueRefresh'); say('The refresh stopped: it was not finished after ' + RUNS + ' runs.', 'stopped'); return; }
    say('Step 1 of 8: looking for new data on GitHub.');
    var sheet = book.getSheetByName(RULES_SHEET), rules = readRules(sheet.getRange(RULES_CHOICE).getValue(), sheet.getRange(RULES_TABLE).getValues());
    var texts = fetchTexts(['status.csv?t=' + start, 'manifest.csv?t=' + start]), status = keyValues(texts[0]), list = {}, listed = readCsv(texts[1]);
    listed.slice(1).forEach(function (r) { list[r[0]] = { sum: r[listed[0].indexOf('sha256')], time: r[listed[0].indexOf('written_utc')] }; });
    if (!list['status.csv'] || list['status.csv'].time !== status.generated_utc) throw new Error('GitHub is still delivering the new files, try again');
    var schedule = scheduleRows(UrlFetchApp.fetchAll([SCHEDULE])[0].getContentText('UTF-8'), Number(status.window_start));
    var key = { data: status.generated_utc, games: markOf(schedule), rules: rulesId(rules.filter(function (r) { return r.points !== 0; })) };
    var info = book.getSheetByName(INFO), before = remembered('NFL done');
    if (before && before.data === key.data && before.games === key.games && before.rules === key.rules) {
      finish(book);
      say('Everything is up to date already: no new data and no changed rules.', 'done');
      return;
    }
    nextRun(8 * MINUTE);                                     // in case Google stops this run
    var plan = remembered('NFL schedule');                   // when this content of the schedule was first seen
    if (!plan || plan.mark !== key.games) plan = remembered('NFL schedule', { mark: key.games, built: digits(new Date(start).toISOString()).slice(0, 14) });
    var statistics = statisticsFor(rules), rows = [];
    for (var season = Number(status.window_end); season >= Number(status.window_start); season--) {
      say('Step 1 of 8: loading season ' + season + ' from GitHub.');
      var names = ['player_week/player_week_' + season + '.csv', 'scored/scored_' + season + '.csv'], pair = fetchTexts(names.map(function (f) { return f + '?t=' + digits(key.data); }));
      names.forEach(function (f, i) { if (list[f].time === key.data) checkCopy(pair[i], list[f].sum); });                       // the files that changed last
      rows = rows.concat(seasonRows(pair[0], pair[1], statistics));
    }
    say('Step 2 of 8: scoring all games with your rules.');
    var files = threeFiles(rows, schedule, statistics, digits(key.data), plan.built), tables = buildTables(files.games, files.schedule, files.about, rules);
    // Column C of the sheet INFO: a mark of the rows in the table. A table with the same rows is not written again, so the next run
    // goes on where the last one ended.
    var known = info.getRange(2, 1, Object.keys(COLUMNS).length, 3).getValues(), marks = known.map(function (line) { return markOf(tables[line[0]]); });
    var open = known.map(function (line, i) { return i; }).filter(function (i) { return String(known[i][2]) !== marks[i]; });
    info.getRange('C1:D1').setValues([['Written from', 'Last refresh']]);
    for (var n = 0; n < open.length; n++) {
      if (!oneTable(book, info, open[n], known[open[n]], tables[known[open[n]][0]], marks[open[n]], start, say)) {
        nextRun(1000);
        say(progressLine(open[n], known[open[n]][0]) + ' Google allows 6 minutes at a time, so the next run starts by itself in about a minute. You can close the spreadsheet.', 'paused');
        return;
      }
    }
    info.getRange('D2').setValue(new Date());
    remembered('NFL done', key);
    finish(book);
    say('Done' + (run > 1 ? ' after ' + run + ' runs' : ' in ' + minutes(Date.now() - start)) + '. Google may need a little longer to recalculate the tabs.', 'done');
  } catch (e) {
    if (run < RUNS && /timed out|try again|server error|unavailable/i.test(e.message)) {                 // Google was busy
      nextRun(MINUTE);
      say('Google was busy (' + e.message + '). The refresh tries again by itself in a minute or two.', 'paused');
      return;
    }
    try { stopClock('continueRefresh'); } catch (other) { /* without the permission there is no clock to stop */ }
    say('The refresh stopped: ' + e.message, 'stopped');
    throw e;
  } finally {
    lock.releaseLock();
  }
}

function progressLine(i, name) { return 'Paused at step ' + (i + 3) + ' of 8 (' + name + ').'; }

function finish(book) {
  stopClock('continueRefresh');
  var stage = book.getSheetByName(STAGE);
  if (stage) book.deleteSheet(stage);
  SpreadsheetApp.flush();
}

/** Writes one table. False: there is not enough time left in this run, and the next run goes on from here. */
function oneTable(book, info, i, line, rows, made, start, say) {
  var name = line[0], wide = COLUMNS[name].length, mark = info.getRange(i + 2, 3), done = rowsLoaded(line[2], made), stage = book.getSheetByName(STAGE);
  if (!stage || stage.getMaxRows() < rows.length || stage.getMaxColumns() < wide) { done = 0; stage = newStage(book, rows.length, wide); }
  mark.setNumberFormat('@');
  if (done === 0) COLUMNS[name].forEach(function (c, k) { stage.getRange(1, k + 1, rows.length, 1).setNumberFormat(TEXT[c] ? '@' : 'General'); });
  say(blockText(i + 3, name, done, rows.length, Date.now() - start));
  while (done < rows.length) {
    if (Date.now() - start > PAUSE) return false;
    var part = rows.slice(done, done + BLOCK);
    stage.getRange(done + 1, 1, part.length, wide).setValues(part);
    SpreadsheetApp.flush();                                  // really written, before it is counted
    done += part.length;
    mark.setValue('loaded ' + done + '|' + made);
    say(blockText(i + 3, name, done, rows.length, Date.now() - start));
  }
  if (Date.now() - start > COPY) return false;
  say('Step ' + (i + 3) + ' of 8: ' + name + ', all rows are loaded. Now copying them into the table; this one step shows no count.');
  var last = putInPlace(book.getSheetByName(name), name, stage, rows.length, wide, Number(line[1]));
  info.getRange(i + 2, 2).setValue(last);
  SpreadsheetApp.flush();
  mark.setValue(made);
  SpreadsheetApp.flush();
  return true;
}

/** How many rows of a table are on the sheet STAGE already, from the same data and rules. */
function rowsLoaded(mark, made) {
  var m = /^loaded (\d+)\|/.exec(String(mark));
  return m && String(mark).slice(m[0].length) === made ? Number(m[1]) : 0;
}

/** For example: Step 3 of 8: PlayerGames, 25,000 of 70,978 rows loaded (35%), after 1 min 10 s. */
function blockText(step, name, done, all, ms) {
  var comma = function (n) { return String(n).replace(/\B(?=(\d{3})+$)/g, ','); };
  return 'Step ' + step + ' of 8: ' + name + ', ' + comma(done) + ' of ' + comma(all) + ' rows loaded (' + Math.floor(100 * done / all) + '%), after ' + minutes(ms) + '.';
}

function newStage(book, rows, wide) {
  var old = book.getSheetByName(STAGE), shown = book.getActiveSheet();
  if (old) book.deleteSheet(old);
  var stage = book.insertSheet(STAGE, book.getNumSheets());
  if (stage.getMaxRows() < rows) stage.insertRowsAfter(stage.getMaxRows(), rows - stage.getMaxRows());
  if (stage.getMaxColumns() < wide) stage.insertColumnsAfter(stage.getMaxColumns(), wide - stage.getMaxColumns());
  if (shown && shown.getName() !== STAGE) book.setActiveSheet(shown);
  stage.hideSheet();
  return stage;
}

/** Copies the rows of STAGE to row 2 and on. The formulas read up to row `last`; rows added before that row are read too. */
function putInPlace(sheet, name, stage, rows, wide, last) {
  var need = rows + 1;
  if (need > last) {
    var more = need - last + (last > 1000 ? SPARE : 50);
    sheet.insertRowsBefore(last, more);
    last += more;
    remember(name, last);
  }
  COLUMNS[name].forEach(function (c, i) { if (TEXT[c]) sheet.getRange(2, i + 1, last - 1, 1).setNumberFormat('@'); });          // so that "8:15" and "20261229" stay text
  stage.getRange(1, 1, rows, wide).copyTo(sheet.getRange(2, 1, rows, wide), { contentsOnly: true });
  if (last > need) sheet.getRange(need + 1, 1, last - need, wide).clearContent();
  return last;
}

function remember(name, last) {
  SpreadsheetApp.getActive().getSheetByName(INFO).getRange(Object.keys(COLUMNS).indexOf(name) + 2, 2).setValue(last);
  SpreadsheetApp.flush();
}
