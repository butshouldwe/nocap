import dataclasses


@dataclasses.dataclass
class Row:
    name: str
    if True:

        def total(self):
            extra = 1
            return len(self.name) + extra
