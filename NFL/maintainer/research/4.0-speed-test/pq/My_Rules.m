// Reads the two tables on the sheet My Scoring. An empty Points cell counts as 0; anything else that is not a number stops
// the refresh with a message that names the row.
let
    ToNumber = (value as any, place as text) as nullable number =>
        if value = null or Text.Trim(Text.From(value)) = "" then
            null
        else
            let
                Parsed = try Number.From(value) otherwise null
            in
                if Parsed = null then
                    error Error.Record("My Scoring", place & " must be a number. Found: " & Text.From(value))
                else
                    Parsed,
    ToGroup = (value as any) as text =>
        let
            Clean = if value = null then "" else Text.Upper(Text.Trim(Text.From(value)))
        in
            if Clean = "K" or Clean = "DST" then Clean else "ALL",
    PointsTable = Excel.CurrentWorkbook(){[Name = "tblScoring"]}[Content],
    BonusTable = Excel.CurrentWorkbook(){[Name = "tblBonus"]}[Content],
    PointRows = List.Transform(
        Table.ToRecords(Table.SelectRows(PointsTable, each [Column] <> null)),
        (r) => {"Points", r[Column], null, null, ToNumber(r[Points], "Points for " & Text.From(r[Statistic])), ToGroup(r[Counts for])}
    ),
    BonusRows = List.Transform(
        Table.ToRecords(Table.SelectRows(BonusTable, each [Column] <> null)),
        (r) => {
            "Bonus",
            r[Column],
            ToNumber(r[From], "Bonus From for " & Text.From(r[Statistic])),
            ToNumber(r[To], "Bonus To for " & Text.From(r[Statistic])),
            ToNumber(r[Points], "Bonus Points for " & Text.From(r[Statistic])),
            ToGroup(r[Counts for])
        }
    ),
    Rules = #table(
        type table [Kind = text, Column = text, Low = nullable number, High = nullable number, Points = nullable number, Group = text],
        PointRows & BonusRows
    ),
    Used = Table.SelectRows(Rules, each [Points] <> null and [Points] <> 0)
in
    Used
