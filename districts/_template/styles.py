"""Looks of single buildings, keyed by OSM way/relation id.  Constructors and keys: templates/looks.py.  Write down what was checked: seen='s' street, 'c' courtyard."""
from looks import A, I, R
APT = {
    # 42440156: A(num='56', street='#b7b0a5', court='#d0cfcb', stair='#567463', seen='sc'),
}
TOWER = {}                                        # dict(num, wall='plain'|'brick', col, accent, balc, plinth, ...)
PUB = {
    # 123: I('#e0bda2', 2, num='52'),             # public building: colour, storeys
    # 456: R('#d9d9d6', 5.0, band='#d8242c', signs=[0]),       # shop: colour, height, sign numbers from signage.py
}
VERANDA = []                                      # kindergarten yards: (x, y, radius, [wall colours], roof colour)
FENCE = {}                                        # OSM fence way id -> colour of a bar fence; others become plain sheet fences
