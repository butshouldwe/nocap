import contextlib
import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    with contextlib.nullcontext():
        score: int = 0
