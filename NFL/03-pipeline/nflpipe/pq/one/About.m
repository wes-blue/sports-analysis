// One row: how new the data is, how many rows the files should have, and how many games the schedule file really has.
let
    Counted = Table.AddColumn(About_Raw, "schedule_rows", each Table.RowCount(Schedule_Raw), Int64.Type)
in
    Counted
