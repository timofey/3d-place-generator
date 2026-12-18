"""District settings.  Standard library only: Blender reads this file too.  Only the first block is required; delete what you do not need.
Local coordinates are metres: x east, y north from ORIGIN."""
TITLE, CITY = __TITLE__, __CITY__
ORIGIN = __ORIGIN__                               # lat, lon.  The same for every district of one city
ELEVATION0 = __ELEVATION__                        # metres above sea level at z = 0.  The same for every district of one city; build.py prints it when None
CORNERS = __CORNERS__

# Default looks for buildings missing from styles.py, so the first build already resembles the place.  None = leave them plain.
#   houses=True     pitched-roof houses, terraces, sheds and low garden apartments, from OSM tags and size (templates/suburban.py)
#   public=True     flat-roofed offices, schools, shops
#   apartment={} tower={}   Soviet 9-storey panel blocks and 12-14 storey point blocks, e.g. apartment=dict(street='#b9b2a7', stair='#7c9a68'), keys in templates/looks.py
DEFAULT_LOOKS = __LOOKS__
STRIPED_KERBS = __POST_SOVIET__                   # black and white kerbs on main streets
YELLOW_ZEBRAS = __POST_SOVIET__                   # white and yellow zebra crossings on main streets
CURB_PARKING_COURTS = ()                          # street names (parts) whose terraces have no garages
# CUSTOM_MARKINGS = True                          # skip the built-in road markings and draw your own in landmarks.py

# Part of the OSM street name -> properties.  First match wins.  Streets not listed get an 8 m carriageway with lane dashes.
STREETS = {
    # 'Ленина': dict(width=11.2,        # metres per carriageway, or {lanes: metres, 0: otherwise}.  Measure: spacing of opposite one-way OSM lines
    #                undivided=True,    # both directions share the asphalt: double centre line
    #                edge_lines=True,   # white edge line, yellow near crossings
    #                median=15.3,       # real grass median: spacing of the two OSM carriageways.  Adds lamps on the median
    #                median_fence=True, lamps='verge', trees='poplar'),      # trees: 'poplar' rows | 'maple'
}
UNDERPASSES = []                                  # dict(street='full OSM name', bridge=(x, y), depth=5.8): elevation data never has them
PAINTED_ISLANDS = []                              # [[(x, y), ...], ...] hatched areas
WALLED_STOPS = ()                                 # names of bus stops with side walls
TREES = dict(parks=[], low=[], clear=[], whitewash=__POST_SOVIET__, yard_poplars=__POST_SOVIET__)
                                                  # parks = OSM way ids; low = (x, y, radius) low planting only; clear = (x, y, radius) no trees
# TREES also takes: lean=(x, y) shift of objects in the satellite image per metre of height (check the roofs in data/align.jpg; default none),
#   shadow=(x, y) shadow per metre of height, min_lum=0.06 for dark imagery,
#   osm_woods=True closed canopy inside natural=wood / landuse=forest, woods_extra=[[(x, y), ...]] more woods, wood_spacing=6.2

VIEWS = {}                                        # render.py cameras: name -> (x, y, z, heading, pitch, vertical fov).  aerial_s/e/n/w and top always exist
PLACES = {}                                       # viewer menu: name -> (camera x, y, height above ground, look-at x, y, height).  'Overview' always exists
