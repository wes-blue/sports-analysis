// Reads the one-row file that says how new the data is and how many rows the other files have. Connection only.
let
    Base = "@BASE@",
    FileName = "about.csv",
    // A new address every ten minutes: Power Query keeps earlier downloads, and an old copy must not come back. GitHub ignores the text.
    Asked = Text.Start(DateTimeZone.ToText(DateTimeZone.UtcNow(), "yyyyMMddHHmm", "en-US"), 11),
    File = Binary.Buffer(
        Web.Contents(Base, [RelativePath = "@FOLDER@about.csv", Query = [at = Asked],
            Timeout = #duration(0, 0, 5, 0), ManualStatusHandling = {404}])
    ),
    Later = "Wait an hour, then click Data > Refresh All again. The old numbers stay until a refresh works.",
    Source = Csv.Document(File, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Wanted = {"data_season", "data_week", "last_gameday", "built_utc", "player_rows", "game_rows", "player_built_no", "games_built_no"},
    Complete =
        if List.IsEmpty(List.Difference(Wanted, Table.ColumnNames(Promoted))) and Table.RowCount(Promoted) = 1 then
            Table.SelectColumns(Promoted, Wanted)
        else
            error Error.Record("NFL data", "The file " & FileName & " could not be read. " & Later),
    Typed = Table.TransformColumnTypes(
        Complete,
        {
            {"data_season", Int64.Type}, {"data_week", Int64.Type}, {"last_gameday", type date}, {"built_utc", type text},
            {"player_rows", Int64.Type}, {"game_rows", Int64.Type}, {"player_built_no", type text}, {"games_built_no", type text}
        },
        "en-US"
    ),
    Checked =
        if Table.RowCount(Typed) = 1 and (try List.NonNullCount(Record.FieldValues(Typed{0})) otherwise 0) = List.Count(Wanted) then
            Typed
        else
            error Error.Record("NFL data", "The file " & FileName & " has an empty or unreadable cell. " & Later)
in
    Checked
