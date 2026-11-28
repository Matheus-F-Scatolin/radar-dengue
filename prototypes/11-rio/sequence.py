"""Prototype 11 ("Rio"): the film as data. Plain Python, no Blender: every other script reads this.

To change the film, edit SHOTS (order, length) and the shot's own file in shots/<name>.py, then
`python3 rio.py film` and `python3 rio.py render`. Only shots whose inputs changed are rendered again.
"""
FPS = 24
RES = (1920, 1080)
SAMPLES = 24            # EEVEE samples of the final pass
CLAY_SAMPLES = 16
WIPE = 12               # frames the clay-to-final wipe takes
SUN_AZ_DEG = 250        # bearing clockwise from north: Rio, late November sunset
SUN_EL_DEG = 11         # lower than this and Corcovado shades all of Botafogo
MOSQ = 0.13             # metres head to abdomen tip: about 20 times life size, so the lens can read her

# name (= shots/<name>.py), frames, frames of clay pass at the start (0 for none), collections shown only here
SHOTS = [
    dict(name="roof", frames=120, clay=30),          # the tank on the roof: she climbs out and takes off
    dict(name="botafogo", frames=144, clay=24),      # the chase downhill over Botafogo, Sugarloaf ahead
    dict(name="cove", frames=96, clay=0),            # low over the cove, Corcovado and the sun behind her
    dict(name="sugarloaf", frames=120, clay=22),     # along the cable car up to the summit
    dict(name="copacabana", frames=120, clay=0),     # down the beach into the sun
    dict(name="christ", frames=132, clay=22),        # round the statue, the bay below
    dict(name="ring", frames=120, clay=20, show=["Ring"]),   # back over the roof: the 500 m ring closes
]
ONLY_IN_SHOT = ["Ring"]     # collections hidden unless a shot lists them under "show"

# places by name: latitude, longitude, and how prep.py finds the exact spot ("peak": highest ground within N m)
PLACES = {
    "sugarloaf": (-22.9493, -43.1546, ("peak", 250)),
    "urca_hill": (-22.9515, -43.1650, ("peak", 200)),
    "christ": (-22.9519, -43.2105, ("peak", 300)),
    "cove": (-22.9440, -43.1760, None),
    "lagoa": (-22.9730, -43.2110, None),
}


def spans():
    """{shot name: (first frame, last frame)} on the film's timeline, frames counted from 1."""
    out, f = {}, 1
    for s in SHOTS:
        out[s["name"]] = (f, f + s["frames"] - 1)
        f += s["frames"]
    return out


def total():
    return sum(s["frames"] for s in SHOTS)
