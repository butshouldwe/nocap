import dataclasses


class Outer:
    if True:

        @dataclasses.dataclass
        class Row:
            name: str
            score: int = 0
