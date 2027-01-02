"""Which cells of the workbook read which: for what is calculated again after a click, and for what a moved cell breaks."""

import re

from openpyxl.utils import range_boundaries


class Links:
    """Which cells read which. As Excel sees it: INDEX(cells,n) reads all the cells, and a name reads what its formula reads."""

    def __init__(self, book, sheets) -> None:
        self.names = {name: defined.attr_text for name, defined in book.defined_names.items()}
        self.reads, self.by_cell, self.areas, self.found = {}, {}, {}, {}
        for sheet in sheets:
            for row in book[sheet].iter_rows():
                for c in row:
                    text = str(getattr(c.value, "text", c.value))
                    if text.startswith("="):
                        self.reads[sheet, c.row, c.column] = areas = frozenset(self.moved(area, c.row, c.column) for area in self.of(text, sheet))
                        for area in areas:
                            one = area[1:3] == area[3:]
                            (self.by_cell if one else self.areas.setdefault(area[0], {})).setdefault(area[:3] if one else area, []).append((sheet, c.row, c.column))

    @staticmethod
    def moved(area: tuple, row: int, column: int) -> tuple:
        sheet, first, left, last, right, rows, columns = area
        down, over = (row - 1) * rows, (column - 1) * columns
        return sheet, first + down, left + over, last + down, right + over

    def of(self, text: str, sheet: str, name: bool = False) -> frozenset[tuple]:
        """The areas a formula reads: sheet, first row and column, last row and column, and whether they move with the cell."""
        if (text, sheet) not in self.found:
            areas, bare = set(), re.sub(r'"[^"]*"', '""', text)
            for quoted, plain, area in re.findall(r"(?:'([^']+)'!|(?<![\w.])(\w+)!|(?<![\w.!$:]))(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![\w(\[])", bare):
                left, first, right, last = range_boundaries(area.replace("$", ""))
                # In a name, "Lists!$J1" means the row of the cell that uses it, counted from row 1
                free = [name and not re.search(sign, area) for sign in (r"\$\d", r"\$[A-Z]")]
                areas.add((quoted or plain or sheet, first, left, last, right, *free))
            for name in set(re.findall(r"(?<![\w!'\[.])[A-Z][A-Za-z0-9]*[a-z][A-Za-z0-9]*(?![\w!(\[])", bare)) & set(self.names):
                areas |= self.of(self.names[name], sheet, True)
            self.found[text, sheet] = frozenset(areas)
        return self.found[text, sheet]

    def after(self, name: str) -> set[tuple]:
        """Every cell that is calculated again when the cells of this name, or of this address, change."""
        done = set()
        (sheet, first, left, last, right, *_), = self.of(self.names.get(name, name), "")
        waiting = [(sheet, r, c) for r in range(first, last + 1) for c in range(left, right + 1)]
        areas = {s: dict(found) for s, found in self.areas.items()}
        while waiting:
            sheet, r, c = waiting.pop()
            hit = [area for area in areas.get(sheet, ()) if area[1] <= r <= area[3] and area[2] <= c <= area[4]]
            for cell in [*self.by_cell.get((sheet, r, c), ()), *(cell for area in hit for cell in areas[sheet].pop(area))]:
                if cell not in done:
                    done.add(cell)
                    waiting.append(cell)
        return done

    def cells(self, name: str) -> set[tuple]:
        return {(sheet, r, c) for sheet, first, left, last, right, *_ in self.of(self.names[name], "") for r in range(first, last + 1) for c in range(left, right + 1)}


def broken_by(book, sheet: str, moved: list[tuple[int, int, int, int]]) -> list:
    """What Excel would change or turn into #REF! when somebody moves one of these blocks of cells of a sheet with the mouse,
    or cuts and pastes cells onto it: first and last row and column of each. Excel does so with a reference that lies in the
    block. Of a larger one it moves or cuts off the end when the block covers that end over its whole width."""
    links, found = Links(book, []), {}

    def covers(block: tuple, top: int, left: int, bottom: int, right: int) -> bool:
        return block[0] <= top and block[1] <= left and bottom <= block[2] and right <= block[3]

    def look(where: str, text: object, on: str, row: int = 1, column: int = 1) -> None:
        if (text := str(getattr(text, "text", text))).startswith("=") and (on == sheet or sheet in text):
            for name, *area in (links.moved(area, row, column) for area in links.of(text, on)):
                if name == sheet:
                    found.setdefault(tuple(area), where)

    for name, text in links.names.items():
        look(name, "=" + text, "")
    for ws in book:
        for row in ws.iter_rows():
            for c in row:
                look(f"{ws.title}!{c.coordinate}", c.value, ws.title, c.row, c.column)
        for rule in ws.data_validations.dataValidation:
            for text in (rule.formula1, rule.formula2):
                look(f"{ws.title}: list {rule.sqref}", f"={text}", ws.title)
        for area in ws.conditional_formatting:
            for rule in area.rules:
                for text in rule.formula:
                    look(f"{ws.title}: marks {area.sqref}", f"={text}", ws.title)
    return [(where, area, block) for area, where in found.items() for block in moved
            if any(covers(block, *end) for top, left, bottom, right in [area]
                   for end in ((top, left, top, right), (bottom, left, bottom, right), (top, left, bottom, left), (top, right, bottom, right)))]
