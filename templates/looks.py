"""Constructors for styles.py entries.
A() 9-storey block: street/court/end = wall colours, stair = stairwell-bay colour, balc = balcony parapet colour, plinth, portal (entrance canopy),
trim (roof edge), wall = panel texture (tile | plain | relief), seam (dark | light), arc = white quarter-circle balcony cut-outs, cbalc = balconies on the
courtyard side, sstripe / patch = accents between windows, seen = sides checked against photos (s street, c courtyard).
I() public building: wall colour, storeys.   R() shop: wall colour, height, band, signs (indices into signage.SIGNS)."""
D = dict(wall='tile', seam='dark', street='#b9b2a7', court='#c9c5bd', end=None, stair='#b9b2a7', balc='#9c968b', btex='pebble',
         plinth='#a05f50', portal='#3a9a92', trim='#8d8a84', arc=False, cbalc=False, sstripe=None, patch=None, seen='')
def A(**k): return {**D, **k}
def I(col, fl, **k): return dict(kind='inst', col=col, fl=fl, wall='plain', plinth='#8f8b84', ends=None, **k)
def R(col, h=4.6, **k): return dict(kind='retail', col=col, h=h, **{**dict(band='#d8d9da', signs=[]), **k})
