"""Plan polygons the ground and the tree detection need before anything is built.  Every name is optional.  May import geo, not ground."""
# from shapely.geometry import Polygon
# ASPHALT = Polygon([...])                        # extra yard asphalt that OSM does not have
# FORECOURT = Polygon([...])                      # cut out of the asphalt, then paved through OVER_ROADS
# OVER_ROADS = {'forecourt': FORECOURT}           # surface class -> polygon, placed before the roads
# def paved(osm): return {'plaza': Polygon([...])}                 # surface classes cut by the roads; earlier ones win
# def materials(PV, K): return {'forecourt': PV('#c8bba6'), 'plaza': PV('#bfaea3')}        # every class above: PV(colour) = pavers, or ((texture, colour), metres per tile, height)
# APPROACH = [(osm_id, edge, width)]              # asphalt path to a main entrance; edge = index in ring(p, .25)
# ROAD_WIDTH = {osm_way_id: metres}               # or fn(id, tags, line) -> metres | Polygon | None (variable width)
# MAIN_EXTRA, YARD_DIRECT, YARD_CUT = ...         # bus bays / flares, parking pockets, curbed islands
# WALK_EXTRA, WALK_CUT, WORN_EXTRA = ...          # extra asphalt sidewalks, slab trims, dirt desire paths
