// What each defense gives up per game to each position, in the latest regular season and the one before it. Rank 1 = gives up the
// most; equal averages share a rank. Only two seasons are read here, so this table costs a fraction of the others.
// Positions: QB, RB, WR, TE, K; OFF = those five together; DST = the other team's D/ST; ALL = OFF and DST.
let
    Measures = {
        "fantasy_points", "passing_yards", "passing_tds", "passing_interceptions", "completions", "attempts", "rushing_yards",
        "rushing_tds", "carries", "receptions", "targets", "receiving_yards", "receiving_tds", "fg_made", "pat_made"
    },
    FirstSeason = About_Raw{0}[data_season] - 1,
    // The file has the newest season first, so reading stops after two seasons.
    TwoSeasons = Table.FirstN(Games_Scored, each [season] >= FirstSeason),
    Recent = Table.SelectRows(TwoSeasons, each [season_type] = "REG"),
    PerGame = Table.Buffer(
        Table.Group(
            Table.SelectColumns(Recent, {"season", "week", "team", "opponent", "venue", "position", "rules_id"} & Measures),
            {"season", "week", "team", "opponent", "venue", "position", "rules_id"},
            List.Transform(Measures, (name) => {name, (rows) => List.Sum(Table.Column(rows, name)), type number})
        )
    ),
    // A game counts only when the statistics of both teams are there: both have a D/ST row.
    Sides = Table.SelectColumns(
        Table.SelectRows(PerGame, each [position] = "DST"), {"season", "week", "team", "opponent", "venue", "rules_id"}
    ),
    Complete = Table.RemoveColumns(
        Table.NestedJoin(
            Sides, {"season", "week", "opponent"}, Table.SelectColumns(Sides, {"season", "week", "team"}), {"season", "week", "team"},
            "other", JoinKind.Inner
        ),
        {"team", "other"}
    ),
    // The games of each defense, newest first. The venue in the file is the player's: his away game is a home game for the defense.
    Games = Table.Buffer(
        Table.Combine(
            Table.Group(
                Complete,
                {"season", "opponent"},
                {{"games", each Table.AddIndexColumn(Table.Sort(_, {{"week", Order.Descending}}), "ago", 1, 1)}}
            )[games]
        )
    ),
    Numbered = Table.ExpandTableColumn(
        Table.NestedJoin(
            PerGame, {"season", "week", "opponent"}, Table.SelectColumns(Games, {"season", "week", "opponent", "ago"}),
            {"season", "week", "opponent"}, "game", JoinKind.Inner
        ),
        "game",
        {"ago"}
    ),
    Relabel = (rows as table, label as text) as table =>
        Table.AddColumn(Table.RemoveColumns(rows, {"position"}), "position", each label, type text),
    AllPositions = Table.Buffer(
        Table.Combine(
            {Numbered, Relabel(Table.SelectRows(Numbered, each [position] <> "DST"), "OFF"), Relabel(Numbered, "ALL")}
        )
    ),
    Positions = {"QB", "RB", "WR", "TE", "K", "OFF", "DST", "ALL"},
    Settings = {
        {"all", each true},
        {"home", each [venue] = "Away"},
        {"away", each [venue] = "Home"},
        {"last 5", each [ago] <= 5},
        {"last 3", each [ago] <= 3}
    },
    Average = (total as number, games as number) as number =>
        Number.Round(Number.Round(total / games, 9), 4, RoundingMode.AwayFromZero),
    // One setting: every defense and position gets a row, also when it gave up nothing.
    ForSetting = (setting as list) as table =>
        let
            Counted = Table.Group(
                Table.SelectRows(Games, setting{1}), {"season", "opponent", "rules_id"}, {{"games", each Table.RowCount(_), Int64.Type}}
            ),
            Grid = Table.ExpandListColumn(Table.AddColumn(Counted, "position", each Positions), "position"),
            Sums = Table.Group(
                Table.SelectRows(AllPositions, setting{1}),
                {"season", "opponent", "position"},
                List.Transform(Measures, (name) => {name, (rows) => List.Sum(Table.Column(rows, name)), type number})
            ),
            Joined = Table.ExpandTableColumn(
                Table.NestedJoin(
                    Grid, {"season", "opponent", "position"}, Sums, {"season", "opponent", "position"}, "sums", JoinKind.LeftOuter
                ),
                "sums",
                Measures
            ),
            Filled = Table.ReplaceValue(Joined, null, 0, Replacer.ReplaceValue, Measures)
        in
            Table.AddColumn(Filled, "setting", each setting{0}, type text),
    // One group: the defenses of one season, setting and position. League average = all their games together.
    Finish = (rows as table) as table =>
        let
            Count = List.Buffer(rows[games]),
            AllGames = List.Sum(Count),
            ForMeasure = (name as text) as list =>
                let
                    Sums = List.Buffer(Table.Column(rows, name)),
                    PerGameValues = List.Buffer(List.Transform({0 .. List.Count(Sums) - 1}, each Average(Sums{_}, Count{_}))),
                    Ordered = List.Buffer(List.Sort(PerGameValues, Order.Descending)),
                    League = Average(List.Sum(Sums), AllGames)
                in
                    {
                        PerGameValues,
                        List.Transform(PerGameValues, each League),
                        List.Transform(PerGameValues, each List.PositionOf(Ordered, _) + 1)
                    },
            Front = {"season", "setting", "opponent", "position", "games"}
        in
            Table.FromColumns(
                Table.ToColumns(Table.SelectColumns(rows, Front))
                    & List.Combine(List.Transform(Measures, ForMeasure))
                    & {rows[rules_id]},
                {"season", "setting", "defense", "position", "games"}
                    & List.Combine(List.Transform(Measures, each {_, _ & "_league", _ & "_rank"}))
                    & {"rules_id"}
            ),
    AllSettings = Table.Combine(List.Transform(Settings, ForSetting)),
    Ranked = Table.Combine(Table.Group(AllSettings, {"season", "setting", "position"}, {{"rows", Finish}})[rows]),
    // The key lets a formula find its row with one MATCH, for example "2026|last 5|LA|WR".
    WithKey = Table.AddColumn(
        Ranked, "key", each Text.From([season]) & "|" & [setting] & "|" & [defense] & "|" & [position], type text
    ),
    Ordered = Table.SelectColumns(WithKey, {"key"} & Table.ColumnNames(Ranked)),
    Typed = Table.TransformColumnTypes(
        Ordered,
        List.Transform({"season", "games"} & List.Transform(Measures, each _ & "_rank"), each {_, Int64.Type})
            & List.Transform({"setting", "defense", "position", "rules_id"}, each {_, type text})
            & List.Transform(Measures & List.Transform(Measures, each _ & "_league"), each {_, type number})
    ),
    Sorted = Table.Sort(
        Typed,
        {
            {"season", Order.Descending}, {"setting", Order.Ascending}, {"position", Order.Ascending},
            {"fantasy_points_rank", Order.Ascending}, {"defense", Order.Ascending}
        }
    ),
    // The same text as in About. If it differs there, this table is left over from an earlier refresh.
    Built = About_Raw{0}[built_utc],
    Stamped = Table.AddColumn(Sorted, "built_utc", each Built, type text)
in
    Stamped
