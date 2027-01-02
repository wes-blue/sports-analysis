// One row per team and played game: real points, spread and total with their results, and the fantasy points that the team scored
// (fp_) and gave up (fpa_). A game is here when its score is known, when the statistics of both teams are there, or when its date
// has passed. Upcoming has all others, so every game of the schedule is in one of the two tables. What is not there yet stays blank,
// never 0, and the tab Checks names the game. A team's games stand together, newest first.
// games_ago counts all played games; fp_games_ago counts only those with fantasy points and is blank for the others.
let
    Positions = {"QB", "RB", "WR", "TE", "K", "DST"},
    ByPosition = Table.Group(
        Table.SelectColumns(Games_Scored, {"season", "week", "team", "rules_id", "built_utc", "position", "fantasy_points"}),
        {"season", "week", "team", "rules_id", "built_utc", "position"},
        {{"points", each Number.Round(List.Sum([fantasy_points]), 2, RoundingMode.AwayFromZero), type number}}
    ),
    Wide = Table.Pivot(ByPosition, Positions, "position", "points"),
    Loaded = Table.SelectRows(Wide, each [DST] <> null and List.NonNullCount({[QB], [RB], [WR], [TE], [K]}) > 0),
    NoBlanks = Table.ReplaceValue(Loaded, null, 0, Replacer.ReplaceValue, Positions),
    WithOffense = Table.AddColumn(
        NoBlanks,
        "OFF",
        each Number.Round(Number.Round([QB] + [RB] + [WR] + [TE] + [K], 9), 2, RoundingMode.AwayFromZero),
        type number
    ),
    Points = Table.Buffer(WithOffense),
    RulesId = List.First(Points[rules_id]),
    // This table is made from both files: built_utc belongs to the player file, games_built_no to the schedule.
    Built = List.First(Points[built_utc]),
    Schedule = Schedule_Raw,
    Common = {"season", "week", "season_type", "game_type", "gameday", "neutral", "total_line", "roof", "last_gameday", "games_built_no"},
    Side = (own as text, other as text, place as text) as table =>
        let
            Columns = {
                {own, "team"}, {other, "opponent"}, {own & "_score", "points_for"}, {other & "_score", "points_against"},
                {own & "_rest", "rest_days"}, {own & "_spread", "spread"}
            },
            Kept = Table.SelectColumns(Schedule, Common & List.Transform(Columns, each _{0})),
            Named = Table.RenameColumns(Kept, Columns)
        in
            Table.AddColumn(Named, "venue", each if [neutral] = 1 then "Neutral" else place, type text),
    Sides = Table.Combine({Side("away", "home", "Away"), Side("home", "away", "Home")}),
    Buckets = {"QB", "RB", "WR", "TE", "K", "OFF", "DST"},
    WithOwn = Table.ExpandTableColumn(
        Table.NestedJoin(Sides, {"season", "week", "team"}, Points, {"season", "week", "team"}, "own", JoinKind.LeftOuter),
        "own",
        Buckets,
        List.Transform(Buckets, each "fp_" & Text.Lower(_))
    ),
    WithBoth = Table.ExpandTableColumn(
        Table.NestedJoin(WithOwn, {"season", "week", "opponent"}, Points, {"season", "week", "team"}, "other", JoinKind.LeftOuter),
        "other",
        Buckets,
        List.Transform(Buckets, each "fpa_" & Text.Lower(_))
    ),
    // Without the statistics of both teams, neither side gets fantasy points.
    HasPoints = Table.AddColumn(WithBoth, "has_points", each [fp_dst] <> null and [fpa_dst] <> null, type logical),
    NoPoints = Table.SelectColumns(Table.SelectRows(HasPoints, each not [has_points]), Table.ColumnNames(Sides)),
    Played = Table.Combine(
        {
            Table.SelectRows(HasPoints, each [has_points]),
            List.Accumulate(
                List.Transform(Buckets, each "fp_" & Text.Lower(_)) & List.Transform(Buckets, each "fpa_" & Text.Lower(_)),
                Table.AddColumn(
                    Table.SelectRows(
                        NoPoints,
                        each ([points_for] <> null and [points_against] <> null) or ([gameday] <> null and [gameday] <= [last_gameday])
                    ),
                    "has_points",
                    each false,
                    type logical
                ),
                (rows, name) => Table.AddColumn(rows, name, each null, type number)
            )
        }
    ),
    WithId = Table.AddColumn(
        Table.AddColumn(Played, "rules_id", each RulesId, type text), "built_utc", each Built, type text
    ),
    Margin = Table.AddColumn(WithId, "margin", each [points_for] - [points_against], Int64.Type),
    Result = Table.AddColumn(
        Margin, "result", each if [margin] = null then null else if [margin] > 0 then "W" else if [margin] < 0 then "L" else "T", type text
    ),
    // The spread has the betting sign (favorite negative), so margin + spread above 0 means that the team beat it.
    AgainstSpread = Table.AddColumn(Result, "margin_v_spread", each [margin] + [spread], type number),
    BeatSpread = Table.AddColumn(
        AgainstSpread,
        "beat_spread",
        each if [margin_v_spread] = null then null else if [margin_v_spread] > 0 then "yes" else if [margin_v_spread] < 0 then "no" else "push",
        type text
    ),
    TotalPoints = Table.AddColumn(BeatSpread, "total_points", each [points_for] + [points_against], Int64.Type),
    OverUnder = Table.AddColumn(
        TotalPoints,
        "over_under",
        each
            if [total_points] = null or [total_line] = null then
                null
            else if [total_points] > [total_line] then
                "over"
            else if [total_points] < [total_line] then
                "under"
            else
                "push",
        type text
    ),
    Numbered = Table.Combine(
        Table.Group(
            OverUnder,
            {"team"},
            {
                {
                    "games",
                    each
                        let
                            Newest = Table.Buffer(Table.Sort(_, {{"season", Order.Descending}, {"week", Order.Descending}})),
                            Has = List.Buffer(Newest[has_points])
                        in
                            Table.AddColumn(
                                Table.AddIndexColumn(Newest, "games_ago", 1, 1),
                                "fp_games_ago",
                                each if [has_points] then List.Count(List.Select(List.FirstN(Has, [games_ago]), each _)) else null,
                                Int64.Type
                            )
                }
            }
        )[games]
    ),
    Shown = Table.SelectColumns(
        Table.Sort(Numbered, {{"team", Order.Ascending}, {"games_ago", Order.Ascending}}),
        {
            "season", "week", "season_type", "game_type", "gameday", "team", "opponent", "venue", "games_ago", "fp_games_ago", "points_for",
            "points_against", "margin", "result", "spread", "margin_v_spread", "beat_spread", "total_line", "total_points",
            "over_under", "rest_days", "roof", "fp_qb", "fp_rb", "fp_wr", "fp_te", "fp_k", "fp_off", "fp_dst", "fpa_qb", "fpa_rb",
            "fpa_wr", "fpa_te", "fpa_k", "fpa_off", "fpa_dst", "rules_id", "built_utc", "games_built_no"
        }
    )
in
    Shown
