import pytest

from game import flip, new_game, view


def test_deck():
    g = new_game()
    assert sorted(g["deck"]) == sorted(list(range(6)) * 2)
    assert view(g)["cards"] == [None] * 12


def test_first(game):
    flip(game, 0)
    assert view(game)["moves"] == 0 and view(game)["cards"][0] == 0


def test_same(game):
    flip(game, 1)
    with pytest.raises(ValueError):
        flip(game, 1)
    assert view(game)["moves"] == 0


def test_pair(game):
    flip(game, 0)
    flip(game, 6)
    assert view(game)["score"] == 100 and view(game)["pairs"] == 1
    with pytest.raises(ValueError):
        flip(game, 0)


def test_miss(game):
    for i in [0, 1, 2, 8]:
        flip(game, i)
    assert view(game)["score"] == 95 and view(game)["cards"][0] is None


def test_reopen(game):
    for i in [0, 1, 0, 6]:
        flip(game, i)
    assert view(game)["pairs"] == 1


def test_win(game):
    for i in range(6):
        assert not view(game)["won"]
        flip(game, i)
        flip(game, i + 6)
    assert view(game)["won"] and view(game)["score"] == 600


def test_floor(game):
    for i in [0, 1, 2, 3] * 65:
        flip(game, i)
    assert view(game)["score"] == 0
