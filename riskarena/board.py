"""The classic 42-territory world map. Ids are positions in TERRITORIES and never change."""
_MAP = [
    ("North America", 5, ["Alaska", "Northwest Territory", "Greenland", "Alberta", "Ontario", "Quebec",
                          "Western United States", "Eastern United States", "Central America"]),
    ("South America", 2, ["Venezuela", "Peru", "Brazil", "Argentina"]),
    ("Europe", 5, ["Iceland", "Scandinavia", "Great Britain", "Northern Europe", "Western Europe", "Southern Europe", "Ukraine"]),
    ("Africa", 3, ["North Africa", "Egypt", "East Africa", "Congo", "South Africa", "Madagascar"]),
    ("Asia", 7, ["Ural", "Siberia", "Yakutsk", "Kamchatka", "Irkutsk", "Mongolia", "Japan", "Afghanistan", "China",
                 "Middle East", "India", "Siam"]),
    ("Australia", 2, ["Indonesia", "New Guinea", "Western Australia", "Eastern Australia"]),
]
# Each border is written once, under whichever end comes first.
_BORDERS = {
    "Alaska": ["Northwest Territory", "Alberta", "Kamchatka"],
    "Northwest Territory": ["Alberta", "Ontario", "Greenland"],
    "Greenland": ["Ontario", "Quebec", "Iceland"],
    "Alberta": ["Ontario", "Western United States"],
    "Ontario": ["Quebec", "Western United States", "Eastern United States"],
    "Quebec": ["Eastern United States"],
    "Western United States": ["Eastern United States", "Central America"],
    "Eastern United States": ["Central America"],
    "Central America": ["Venezuela"],
    "Venezuela": ["Peru", "Brazil"],
    "Peru": ["Brazil", "Argentina"],
    "Brazil": ["Argentina", "North Africa"],
    "Iceland": ["Great Britain", "Scandinavia"],
    "Great Britain": ["Scandinavia", "Northern Europe", "Western Europe"],
    "Scandinavia": ["Northern Europe", "Ukraine"],
    "Northern Europe": ["Western Europe", "Southern Europe", "Ukraine"],
    "Western Europe": ["Southern Europe", "North Africa"],
    "Southern Europe": ["Ukraine", "North Africa", "Egypt", "Middle East"],
    "Ukraine": ["Ural", "Afghanistan", "Middle East"],
    "North Africa": ["Egypt", "East Africa", "Congo"],
    "Egypt": ["East Africa", "Middle East"],
    "East Africa": ["Congo", "South Africa", "Madagascar", "Middle East"],
    "Congo": ["South Africa"],
    "South Africa": ["Madagascar"],
    "Ural": ["Siberia", "Afghanistan", "China"],
    "Siberia": ["Yakutsk", "Irkutsk", "Mongolia", "China"],
    "Yakutsk": ["Kamchatka", "Irkutsk"],
    "Kamchatka": ["Irkutsk", "Mongolia", "Japan"],
    "Irkutsk": ["Mongolia"],
    "Mongolia": ["Japan", "China"],
    "Afghanistan": ["China", "India", "Middle East"],
    "China": ["India", "Siam"],
    "Middle East": ["India"],
    "India": ["Siam"],
    "Siam": ["Indonesia"],
    "Indonesia": ["New Guinea", "Western Australia"],
    "New Guinea": ["Western Australia", "Eastern Australia"],
    "Western Australia": ["Eastern Australia"],
}

TERRITORIES = [t for _, _, ts in _MAP for t in ts]
N = len(TERRITORIES)
_ID = {t: i for i, t in enumerate(TERRITORIES)}
CONTINENTS = [{"id": i, "name": n, "bonus": b, "territories": [_ID[t] for t in ts]} for i, (n, b, ts) in enumerate(_MAP)]
CONTINENT_OF = [c["id"] for c in CONTINENTS for _ in c["territories"]]
_nb = [set() for _ in range(N)]
for _a, _bs in _BORDERS.items():
    for _b in _bs:
        _nb[_ID[_a]].add(_ID[_b])
        _nb[_ID[_b]].add(_ID[_a])
NEIGHBOURS = [sorted(s) for s in _nb]
# Every (from, to) pair, in a fixed order: handy as a fixed-size "which attack" output for a network.
EDGES = [(a, b) for a in range(N) for b in NEIGHBOURS[a]]

# Cards: 0-41 show that territory; 42 and 43 are wild.
N_CARDS = N + 2
SYMBOLS = ["infantry", "cavalry", "artillery", "wild"]
SYMBOL_OF = [t % 3 for t in range(N)] + [3, 3]


def map_json():
    return {
        "territories": [{"id": i, "name": n, "continent": CONTINENT_OF[i], "neighbours": NEIGHBOURS[i]} for i, n in enumerate(TERRITORIES)],
        "continents": CONTINENTS,
        "edges": [list(e) for e in EDGES],
        "cards": [{"id": i, "symbol": SYMBOLS[SYMBOL_OF[i]], "territory": i if i < N else None} for i in range(N_CARDS)],
    }
