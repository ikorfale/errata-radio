"""Check sky.py against astropy (run with ~/venv/bin/python, which has astropy).
Moon: illumination from astropy's moon/sun geometry at 40 times over 2026-2027.
Sun: altitude of the sun (-0.833 deg, apparent with no refraction model -> geometric) searched near sky.py's
rise/set at 6 cities x 8 dates; reports the worst minute error."""
import math, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from astropy.utils import iers
iers.conf.auto_download = False
from astropy.time import Time
from astropy.coordinates import get_body, get_sun, EarthLocation, AltAz
import astropy.units as u
import sky

t0 = 1767225600  # 2026-01-01
worst_il, worst_age = 0, 0
for k in range(40):
    t = t0 + k * 18.3 * 86400
    at = Time(t, format="unix")
    m, s = get_body("moon", at), get_sun(at)
    elong = s.separation(m).rad
    i = math.atan2(s.distance.to(u.km).value * math.sin(elong),
                   m.distance.to(u.km).value - s.distance.to(u.km).value * math.cos(elong))
    il = (1 + math.cos(i)) / 2
    worst_il = max(worst_il, abs(il - sky.moon(t)["illum"]))
print("moon: worst |illum error| over 40 times = %.4f" % worst_il)

worst = 0
for name, lat, lon in sky.CITIES:
    loc = EarthLocation(lat=lat * u.deg, lon=lon * u.deg)
    for k in range(8):
        t = t0 + 12 * 3600 + k * 45 * 86400
        r, st = sky.sun_times(t, lat, lon)
        if isinstance(r, str):
            continue
        for ev in (r, st):
            grid = ev + np.arange(-900, 901, 20)
            alt = get_sun(Time(grid, format="unix")).transform_to(
                AltAz(obstime=Time(grid, format="unix"), location=loc)).alt.deg
            cross = np.where(np.diff(np.sign(alt + 0.833)) != 0)[0]
            err = min(abs(grid[c] - ev) for c in cross) / 60 if len(cross) else 99
            worst = max(worst, err)
print("sun: worst rise/set error = %.1f min (99 = no crossing within 15 min)" % worst)
