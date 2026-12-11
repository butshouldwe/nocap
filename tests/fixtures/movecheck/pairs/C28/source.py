import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    score = 0
    note = "plain"
