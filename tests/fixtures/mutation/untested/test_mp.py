from mp import verdict


def test_positive() -> None:
    assert verdict(5)


def test_one() -> None:
    assert verdict(1)


def test_zero() -> None:
    assert not verdict(0)


def test_negative() -> None:
    assert not verdict(-1)
