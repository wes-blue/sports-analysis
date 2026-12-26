// TeamGames: one row per team per played game: venue, score, and the points each position scored and allowed.
// No scoring happens here: the points are already in the file. This query only downloads, reads and types.
let
    Source = Csv.Document(
        Web.Contents(
            "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/team_games.csv",
            [Timeout = #duration(0, 0, 10, 0)]
        ),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    AllColumns = Table.ColumnNames(Promoted),
    WholeColumns = List.Intersect({AllColumns, {"season", "week", "team_game_no", "season_game_no", "points_for", "points_against"}}),
    TextColumns = List.Intersect({AllColumns, {"game_id", "season_type", "game_type", "game_date", "team", "opponent", "venue", "result"}}),
    NumberColumns = List.Difference(AllColumns, WholeColumns & TextColumns),
    BlankToNull = Table.ReplaceValue(Promoted, "", null, Replacer.ReplaceValue, AllColumns),
    Typed = Table.TransformColumnTypes(
        BlankToNull,
        List.Transform(WholeColumns, each {_, Int64.Type})
            & List.Transform(TextColumns, each {_, type text})
            & List.Transform(NumberColumns, each {_, type number}),
        "en-US"
    )
in
    Typed
