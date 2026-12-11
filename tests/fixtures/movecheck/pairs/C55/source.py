import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    for _ in range(1):
        score: int = 0
    del _
