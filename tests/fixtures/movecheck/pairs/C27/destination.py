import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    note = "plain"
