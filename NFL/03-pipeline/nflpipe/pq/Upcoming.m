// Upcoming: the games of the open week and the next one that have no final score yet (dates and times as listed, US Eastern).
// No scoring happens here: the points are already in the file. This query only downloads, reads and types.
let
    Source = Csv.Document(
        Web.Contents(
            "https://raw.githubusercontent.com/wes-blue/sports-analysis/main/NFL/04-data/matchup/upcoming.csv",
            [Timeout = #duration(0, 0, 10, 0)]
        ),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    AllColumns = Table.ColumnNames(Promoted),
    WholeColumns = List.Intersect({AllColumns, {"season", "week", "neutral"}}),
    TextColumns = List.Intersect({AllColumns, {"season_type", "game_type", "game_id", "game_date", "game_time", "away", "home", "label"}}),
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
