import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    score: int = 0
    note = "plain"
