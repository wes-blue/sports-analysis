// Downloads the raw statistics (no scoring) and gives every column its type. The file has no blank numbers.
let
    Source = Csv.Document(
        Binary.Decompress(
            Web.Contents(
                "https://raw.githubusercontent.com/wes-blue/sports-analysis/agents/pensive-noether-dxfoz6/NFL/maintainer/research/4.0-speed-test/player_games.csv.gz",
                [Timeout = #duration(0, 0, 5, 0)]
            ),
            Compression.GZip
        ),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    WholeColumns = {"season", "week"},
    TextColumns = {"season_type", "player_id", "player", "position", "team", "opponent", "venue"},
    NumberColumns = List.Difference(Table.ColumnNames(Promoted), WholeColumns & TextColumns),
    Typed = Table.TransformColumnTypes(
        Promoted,
        List.Transform(WholeColumns, each {_, Int64.Type})
            & List.Transform(TextColumns, each {_, type text})
            & List.Transform(NumberColumns, each {_, type number}),
        "en-US"
    )
in
    Typed
