"""Игровые правила. Все индексы начинаются с нуля."""

from secrets import SystemRandom


def new_game():
    deck = list(range(6)) * 2
    SystemRandom().shuffle(deck)
    return dict(deck=deck, matched=[], opened=[], moves=0)


def view(g):
    visible = g["matched"] + g["opened"]
    pairs = len(g["matched"]) // 2
    return dict(
        cards=[v if i in visible else None for i, v in enumerate(g["deck"])],
        matched=g["matched"],
        moves=g["moves"],
        pairs=pairs,
        score=max(0, 100 * pairs - 5 * (g["moves"] - pairs)),
        won=pairs == 6,
    )


def flip(g, i):
    if len(g["opened"]) == 2:
        g["opened"] = []
    if i in g["matched"] or i in g["opened"]:
        raise ValueError("Карта уже открыта")
    g["opened"].append(i)
    if len(g["opened"]) == 2:
        g["moves"] += 1
        a, b = g["opened"]
        if g["deck"][a] == g["deck"][b]:
            g["matched"] += g["opened"]
            g["opened"] = []
