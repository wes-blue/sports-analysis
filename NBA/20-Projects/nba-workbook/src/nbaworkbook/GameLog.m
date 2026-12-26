// GameLog: one season, game by game, straight from SportsDataverse. The season is picked on the Start sheet.
// The rules for who played are those of the pipeline (00-Governance/TABLES.md, section 1).
let
    Read = (site as text, path as text) as table =>
        Table.PromoteHeaders(
            Csv.Document(
                Web.Contents(site, [RelativePath = path, Timeout = #duration(0, 0, 5, 0)]),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            ),
            [PromoteAllScalars = true]
        ),
    ReadOwn = (file as text) as table => Read("https://raw.githubusercontent.com", "@FOLDER@" & file),

    // The season: the one picked, or the current one
    Picked = try Text.From(Excel.CurrentWorkbook(){[Name = "GameLogSeason"]}[Content]{0}[Column1]) otherwise null,
    SeasonRows = ReadOwn("data/seasons.csv"),
    Matching = Table.SelectRows(SeasonRows, each [season_label] = Picked),
    Season = if Table.RowCount(Matching) > 0 then Matching{0} else Table.SelectRows(SeasonRows, each [is_current] = "1"){0},

    // Download, keep the columns used here and give them the names of the published tables
    Names = {
        {"season", "season"}, {"season_type", "season_type"}, {"game_date", "game_date"}, {"game_id", "game_id"},
        {"athlete_id", "player_id"}, {"athlete_display_name", "player"}, {"athlete_position_abbreviation", "position"},
        {"team_id", "team_id"}, {"team_abbreviation", "team"}, {"home_away", "home_away"},
        {"opponent_team_id", "opponent_id"}, {"opponent_team_abbreviation", "opponent"},
        {"team_score", "team_score"}, {"opponent_team_score", "opponent_score"},
        {"starter", "starter"}, {"did_not_play", "did_not_play"}, {"reason", "reason"},
        {"minutes", "min"}, {"points", "pts"}, {"rebounds", "reb"}, {"assists", "ast"},
        {"three_point_field_goals_made", "fg3m"}, {"steals", "stl"}, {"blocks", "blk"}, {"turnovers", "tov"},
        {"offensive_rebounds", "oreb"}, {"defensive_rebounds", "dreb"}, {"fouls", "pf"}, {"plus_minus", "plus_minus"},
        {"field_goals_made", "fgm"}, {"field_goals_attempted", "fga"}, {"three_point_field_goals_attempted", "fg3a"},
        {"free_throws_made", "ftm"}, {"free_throws_attempted", "fta"}
    },
    Counts = {"min", "pts", "reb", "ast", "fg3m", "stl", "blk", "tov", "oreb", "dreb", "pf", "plus_minus", "fgm", "fga", "fg3a", "ftm", "fta"},
    Source = Read("https://github.com", Text.AfterDelimiter(Season[player_box_url], "https://github.com/")),
    Renamed = Table.RenameColumns(Table.SelectColumns(Source, List.Transform(Names, each _{0})), List.Select(Names, each _{0} <> _{1})),
    // The older files write "--" for a missing number; plus_minus is written as "+7"
    DashToBlank = Table.ReplaceValue(Renamed, "--", "", Replacer.ReplaceValue, Counts),
    NoPlus = Table.ReplaceValue(DashToBlank, "+", "", Replacer.ReplaceText, {"plus_minus"}),
    BlankToNull = Table.ReplaceValue(NoPlus, "", null, Replacer.ReplaceValue, Table.ColumnNames(NoPlus)),
    Typed = Table.Buffer(Table.TransformColumnTypes(
        BlankToNull,
        List.Transform(Counts & {"season", "team_score", "opponent_score"}, each {_, Int64.Type}) & {{"game_date", type date}}
            & List.Transform(
                {"season_type", "game_id", "player_id", "player", "position", "team_id", "team", "home_away", "opponent_id", "opponent", "starter", "did_not_play", "reason"},
                each {_, type text}
            ),
        "en-US"
    )),

    // NBA teams only, no preseason, and only players who played. A blank count is 0.
    TeamIds = List.Buffer(List.Transform({1 .. 30}, each Text.From(_))),
    Lower = (value) as text => if value = null then "" else Text.Lower(Text.Trim(value)),
    Played = Table.SelectRows(
        Typed,
        each List.Contains(TeamIds, [team_id]) and List.Contains(TeamIds, [opponent_id])
            and List.Contains({"2", "3", "5"}, [season_type])
            and [min] <> null and Lower([did_not_play]) <> "true"
            and ([reason] <> null or List.AnyTrue(List.Transform(Record.ToList(Record.SelectFields(_, Counts)), each _ <> null and _ <> 0)))
    ),
    Filled = Table.ReplaceValue(Played, null, 0, Replacer.ReplaceValue, Counts),

    // The source lists a few players under two IDs. Where both are in one game, the row of the first ID counts.
    Fixes = ReadOwn("config/player_id_fixes.csv"),
    SecondIds = List.Buffer(Fixes[second_id]),
    FirstIds = List.Buffer(Fixes[player_id]),
    OneId = (id) => let at = List.PositionOf(SecondIds, id) in if at < 0 then id else FirstIds{at},
    FirstListed = List.Buffer(Table.TransformRows(Table.SelectRows(Typed, each List.Contains(FirstIds, [player_id])), each [game_id] & "/" & [player_id])),
    OnceEach = Table.SelectRows(Filled, each not List.Contains(SecondIds, [player_id]) or not List.Contains(FirstListed, [game_id] & "/" & OneId([player_id]))),
    SameId = Table.Distinct(Table.TransformColumns(OnceEach, {{"player_id", OneId, type text}}), {"game_id", "player_id"}),

    Labelled = Table.TransformColumns(
        SameId,
        {
            {"season_type", each if _ = "2" then "REG" else if _ = "3" then "POST" else "PLAYIN", type text},
            {"position", each if List.Contains({"G", "PG", "SG"}, _) then "G" else if List.Contains({"F", "SF", "PF"}, _) then "F" else if _ = "C" then "C" else null, type text},
            {"home_away", each Text.Upper(_), type text},
            {"starter", each if Lower(_) = "true" then 1 else 0, Int64.Type}
        }
    ),

    // Calculated columns
    Tens = (r as record) as number => List.Count(List.Select({r[pts], r[reb], r[ast], r[stl], r[blk]}, each _ >= 10)),
    Share = (part as number, whole as number) => if whole = 0 then null else part / whole,
    New = {
        {"result", (r) => if r[team_score] = null or r[opponent_score] = null then null else if r[team_score] > r[opponent_score] then "W" else "L", type text},
        {"pra", (r) => r[pts] + r[reb] + r[ast], Int64.Type},
        {"pr", (r) => r[pts] + r[reb], Int64.Type},
        {"pa", (r) => r[pts] + r[ast], Int64.Type},
        {"ra", (r) => r[reb] + r[ast], Int64.Type},
        {"sb", (r) => r[stl] + r[blk], Int64.Type},
        {"fg_pct", (r) => Share(r[fgm], r[fga]), type number},
        {"fg3_pct", (r) => Share(r[fg3m], r[fg3a]), type number},
        {"ft_pct", (r) => Share(r[ftm], r[fta]), type number},
        {"efg_pct", (r) => Share(r[fgm] + 0.5 * r[fg3m], r[fga]), type number},
        {"ts_pct", (r) => Share(r[pts], 2 * (r[fga] + 0.44 * r[fta])), type number},
        {"dd", (r) => if Tens(r) >= 2 then 1 else 0, Int64.Type},
        {"td", (r) => if Tens(r) >= 3 then 1 else 0, Int64.Type}
    },
    Calculated = List.Accumulate(New, Labelled, (t, c) => Table.AddColumn(t, c{0}, c{1}, c{2})),

    // Fantasy points, one column per scoring set in the scoring file
    Scoring = ReadOwn("config/fantasy_scoring.csv"),
    StatNames = List.Transform(Table.Column(Scoring, Table.ColumnNames(Scoring){0}), each Lower(_)),
    Sets = List.Select(
        List.Skip(Table.ColumnNames(Scoring), 2),
        each List.AnyTrue(List.Transform(Table.Column(Scoring, _), each Lower(_) <> ""))
    ),
    Points = (set as text) as function =>
        let
            Values = List.Transform(Table.Column(Scoring, set), each if Lower(_) = "" then 0 else Number.FromText(_, "en-US")),
            Used = List.Buffer(List.Select(List.Zip({StatNames, Values}), each _{1} <> 0))
        in
            (r) => List.Sum(List.Transform(Used, each Record.Field(r, _{0}) * _{1}) & {0}),
    WithPoints = List.Accumulate(Sets, Calculated, (t, set) => Table.AddColumn(t, "fp_" & Text.Trim(set), Points(set), type number)),

    // game_order counts up through the season, so the workbook can find a player's latest games
    Ascending = Table.Sort(WithPoints, {{"game_date", Order.Ascending}, {"game_id", Order.Ascending}, {"team", Order.Ascending}, {"player", Order.Ascending}}),
    Ordered = Table.TransformColumnTypes(Table.AddIndexColumn(Ascending, "game_order", 1, 1), {{"game_order", Int64.Type}}, "en-US"),
    First = {@HEADER@},
    Result = Table.SelectColumns(Ordered, First & List.Transform(Sets, each "fp_" & Text.Trim(_)))
in
    Table.Sort(Result, {{"game_order", Order.Descending}})
