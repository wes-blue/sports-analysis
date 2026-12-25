// Reads the rules in use from the tab My Scoring: the yellow box chooses the league's numbers or your own. Connection only.
// A number that is missing or wrong stops the refresh, and the message names the rule.
let
    Box = Excel.CurrentWorkbook(){[Name = "Rules_Choice"]}[Content]{0}[Column1],
    // Without regard to capitals, as the formulas on the tab compare it.
    Choice = if Box is text then Text.Lower(Box) else "",
    Sheet = Excel.CurrentWorkbook(){[Name = "tblRules"]}[Content],
    PointsColumn = if Choice = "my own rules" then "My rule" else "League rule",
    // A heading such as "Passing" has no statistic.
    RuleRows =
        if Choice = "league rules" or Choice = "my own rules" then
            Table.SelectRows(Sheet, each [statistic] <> null and [statistic] <> "")
        else
            error Error.Record("My Scoring", "Choose ""League rules"" or ""My own rules"" in the yellow box, then refresh again."),
    ToPoints = (rule as record) as number =>
        let
            Found = try Record.Field(rule, PointsColumn) otherwise "an error"
        in
            if Found is number and Found >= -100 and Found <= 100 then
                Found
            else
                error
                    Error.Record(
                        "My Scoring",
                        "The rule """ & Record.Field(rule, "Points for each ...")
                            & """ needs a number from -100 to 100. Correct it on the tab My Scoring, then refresh again. Found: "
                            & (if Found = null then "an empty box" else Text.From(Found))
                    ),
    Rules = Table.FromRecords(
        List.Transform(
            Table.ToRecords(RuleRows),
            (rule) => [
                statistic = rule[statistic],
                from = rule[from],
                to = rule[to],
                counts_for = rule[counts_for],
                check_no = rule[check_no],
                points = ToPoints(rule)
            ]
        ),
        type table [
            statistic = text, from = nullable number, to = nullable number, counts_for = text, check_no = number, points = number
        ]
    ),
    Used = Table.SelectRows(Rules, each [points] <> 0)
in
    Used
