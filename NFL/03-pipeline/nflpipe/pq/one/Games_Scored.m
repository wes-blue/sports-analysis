// Adds the fantasy points of every game, counted with the rules in use, and the check number of those rules. Connection only.
// PlayerGames, PlayerSeasons, TeamGames and DefenseRanks start from here.
let
    Raw = Games_Raw,
    Rules = List.Buffer(Table.ToRecords(My_Rules)),
    Statistics = List.Distinct(List.Transform(Rules, each [statistic])),
    Unknown = List.Difference(Statistics, Table.ColumnNames(Raw)),
    Known =
        if List.IsEmpty(Unknown) then
            Raw
        else
            error
                Error.Record(
                    "NFL data",
                    "The file player_games.csv.gz has no column """ & Unknown{0}
                        & """. Wait ten minutes, then click Data > Refresh All again. If it stays, download the newest workbook."
                ),
    // Only the columns that the other queries show and the statistics of the rules in use.
    Shown = {
        "season", "week", "data_season", "season_type", "player_id", "player", "position", "team", "opponent", "venue", "built_no",
        "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards", "rushing_tds", "carries", "receptions",
        "targets", "receiving_yards", "receiving_tds", "fumbles_lost_total", "fg_made", "fg_missed", "pat_made", "pat_missed",
        "dst_sacks", "dst_interceptions", "dst_fumble_recoveries", "dst_points_allowed", "dst_yards_allowed", "published_points"
    },
    Needed = Table.SelectColumns(
        Known, List.Select(Table.ColumnNames(Raw), each List.Contains(Shown, _) or List.Contains(Statistics, _))
    ),
    Names = List.Buffer(Table.ColumnNames(Needed)),
    Width = List.Count(Names),
    // A cell that is empty or cannot be read stops the refresh. It never becomes a silent blank.
    Complete = (values as list) as logical => List.NonNullCount(values) = Width and not List.Contains(values, ""),
    Checked = Table.SelectRows(
        Needed,
        each
            if (try Complete(Record.FieldValues(_)) otherwise false) then
                true
            else
                error
                    Error.Record(
                        "NFL data",
                        "The file player_games.csv.gz has an empty or unreadable cell. Wait an hour, then click Data > Refresh All again. The old numbers stay until a refresh works."
                    )
    ),
    // Points or yards allowed that are not known yet are -1 in the file. They become blank, and no rule counts a blank.
    AllowedColumns = List.Select(Names, each Text.EndsWith(_, "_allowed") or Text.Contains(_, "_allowed_")),
    Blanked = Table.ReplaceValue(Checked, -1, null, Replacer.ReplaceValue, AllowedColumns),
    // The tab My Scoring calculates the same check numbers (Rules_Id). If they differ, a change is not applied yet. Four sums, with
    // the weights 1, n, n*n and n*n*n: two sets that differ in one to four rules can never give the same four sums. The fifth sum,
    // with irregular weights, tells apart sets that differ in more rules.
    CheckSum = (weight as function) as text =>
        Number.ToText(
            List.Sum(
                {0}
                    & List.Transform(
                        Rules,
                        (rule) => Number.Round(rule[points] * 1000000, 0, RoundingMode.AwayFromZero) * weight(rule[check_no])
                    )
            ),
            "0",
            "en-US"
        ),
    Irregular = (n) => let m = n + 64 in Number.Mod(m * m * m * m * m, 99991),
    RulesId = Text.Combine(List.Transform({(n) => 1, (n) => n, (n) => n * n, (n) => n * n * n, Irregular}, CheckSum), "|"),
    // Kickers and D/ST have rules of their own. Each group gets its list: where the statistic is, and what it is worth.
    PlanFor = (group as text) as record =>
        let
            Mine = List.Select(Rules, each [counts_for] = "ALL" or [counts_for] = group),
            PerUnitRules = List.Select(Mine, (rule) => rule[from] = null and rule[to] = null),
            StepRules = List.Select(Mine, (rule) => rule[from] <> null or rule[to] <> null)
        in
            [
                At = List.Buffer(List.Transform(PerUnitRules, (rule) => List.PositionOf(Names, rule[statistic]))),
                Worth = List.Buffer(List.Transform(PerUnitRules, (rule) => rule[points])),
                Count = List.Count(PerUnitRules),
                Steps = List.Buffer(
                    List.Transform(StepRules, (rule) => {List.PositionOf(Names, rule[statistic]), rule[from], rule[to], rule[points]})
                )
            ],
    PlanK = PlanFor("K"),
    PlanDST = PlanFor("DST"),
    PlanOther = PlanFor("OTHER"),
    PositionAt = List.PositionOf(Names, "position"),
    Score = (values as list) as number =>
        let
            Position = values{PositionAt},
            Plan = if Position = "K" then PlanK else if Position = "DST" then PlanDST else PlanOther,
            At = Plan[At],
            Worth = Plan[Worth],
            PerUnit = List.Sum(List.Transform({0 .. Plan[Count] - 1}, (i) => values{At{i}} * Worth{i})),
            Extra = List.Sum(
                List.Transform(
                    Plan[Steps],
                    (step) =>
                        let
                            v = values{step{0}}
                        in
                            if v <> null and (step{1} = null or v >= step{1}) and (step{2} = null or v <= step{2}) then
                                step{3}
                            else
                                0
                )
            ),
            Total = (if PerUnit = null then 0 else PerUnit) + (if Extra = null then 0 else Extra)
        in
            Number.Round(Number.Round(Total, 9), 2, RoundingMode.AwayFromZero),
    Scored = Table.AddColumn(Blanked, "fantasy_points", each Score(Record.FieldValues(_)), type number),
    // Fullbacks count as running backs everywhere.
    Positions = Table.ReplaceValue(Scored, "FB", "RB", Replacer.ReplaceValue, {"position"}),
    WithId = Table.AddColumn(Positions, "rules_id", each RulesId, type text),
    // The file carries the time of its last change in every row, so each table shows which copy of the file it was made from. The
    // tab My Scoring compares it with About: a difference means that the table is left over from an earlier refresh.
    Stamped = Table.RenameColumns(WithId, {{"built_no", "built_utc"}})
in
    Stamped
