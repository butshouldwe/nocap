import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    score: int = 0
    weight: float = 1.0
    note = "plain"
