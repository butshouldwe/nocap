import dataclasses


class Outer:
    if True:

        @dataclasses.dataclass
        class Row:
            name: str
            score = 0
