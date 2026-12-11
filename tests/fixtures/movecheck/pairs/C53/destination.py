import dataclasses


@dataclasses.dataclass
class Row:
    name: str

    def total(self):
        extra: int = 1
        return len(self.name) + extra
