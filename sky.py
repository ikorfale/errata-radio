"""sky.py: moon phase and sunrise/sunset as pure functions of UTC time, no network, no dependencies.

Why pure: a movement must replay from its hour alone (manifest + seed). Live weather would need recording;
the sky does not, so it can colour the music without breaking replay. Checked against astropy in tests/sky_check.py.

Accuracy (tests/sky_check.py vs astropy 8.0.3, 18.12.2026): moon illumination worst error 0.0028 over 40 times
in 2026-2027 (age_days and the phase name are not checked); sunrise/sunset worst 0.3 min at the 6 cities x 8 dates.
Good enough for colour, not for navigation.
"""
import math

SYNODIC = 29.530588853
# cities on the display: (name, lat, lon); longitudes east positive
CITIES = (("Reykjavik", 64.1466, -21.9426), ("Lisbon", 38.7223, -9.1393), ("Nairobi", -1.2921, 36.8219),
          ("Almaty", 43.2389, 76.8897), ("Tokyo", 35.6762, 139.6503), ("Ushuaia", -54.8019, -68.3030))


def _jd(t):
    return t / 86400.0 + 2440587.5


def moon(t):
    """t = UTC seconds. Returns dict(illum 0..1, age_days 0..29.5, waxing bool, name)."""
    d = _jd(t) - 2451545.0
    T = d / 36525.0
    # mean elements (Meeus ch. 47, truncated to the main terms)
    D = math.radians((297.8501921 + 445267.1114034 * T) % 360)     # elongation
    M = math.radians((357.5291092 + 35999.0502909 * T) % 360)      # sun anomaly
    Mp = math.radians((134.9633964 + 477198.8675055 * T) % 360)    # moon anomaly
    F = math.radians((93.2720950 + 483202.0175233 * T) % 360)
    # true elongation: main periodic terms of moon longitude minus sun equation of centre
    lon_corr = (6.289 * math.sin(Mp) - 1.274 * math.sin(Mp - 2 * D) + 0.658 * math.sin(2 * D)
                + 0.214 * math.sin(2 * Mp) - 0.186 * math.sin(M) - 0.114 * math.sin(2 * F))
    sun_c = 1.915 * math.sin(M) + 0.020 * math.sin(2 * M)
    elong = (math.degrees(D) + lon_corr - sun_c) % 360
    # phase angle (Meeus 48.4, truncated)
    i = 180 - math.degrees(D) - 6.289 * math.sin(Mp) + 2.100 * math.sin(M) - 1.274 * math.sin(2 * D - Mp) \
        - 0.658 * math.sin(2 * D) - 0.214 * math.sin(2 * Mp) - 0.110 * math.sin(D)
    illum = (1 + math.cos(math.radians(i))) / 2
    age = elong / 360 * SYNODIC
    waxing = elong < 180
    names = ["new moon", "waxing crescent", "first quarter", "waxing gibbous", "full moon",
             "waning gibbous", "last quarter", "waning crescent"]
    name = names[int(((elong + 22.5) % 360) // 45)]
    return {"illum": round(illum, 4), "age_days": round(age, 2), "waxing": waxing, "name": name}


def _sun_decl_eqt(jd):
    n = jd - 2451545.0
    L = (280.460 + 0.9856474 * n) % 360
    g = math.radians((357.528 + 0.9856003 * n) % 360)
    lam = math.radians(L + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.degrees(math.atan2(math.cos(eps) * math.sin(lam), math.cos(lam))) % 360
    decl = math.asin(math.sin(eps) * math.sin(lam))
    eqt = ((L - ra + 180) % 360 - 180) * 4          # minutes
    return decl, eqt


def sun_times(t, lat, lon):
    """Sunrise and sunset (UTC seconds) for the UTC calendar day containing t at (lat, lon), using the
    standard -0.833 deg altitude. Returns (rise, set); None for polar day/night ('day'/'night' strings)."""
    day0 = math.floor(t / 86400) * 86400
    out = []
    for sign in (-1, 1):
        noon = day0 + 43200 - lon * 240                        # first guess: local solar noon
        for _ in range(3):                                     # refine with declination at the event
            decl, eqt = _sun_decl_eqt(_jd(noon))
            phi = math.radians(lat)
            c = (math.sin(math.radians(-0.833)) - math.sin(phi) * math.sin(decl)) / (math.cos(phi) * math.cos(decl))
            if c > 1:
                return "night", "night"
            if c < -1:
                return "day", "day"
            H = math.degrees(math.acos(c))
            ev = day0 + (720 - 4 * lon - eqt + sign * 4 * H) * 60
            noon = ev
        out.append(ev)
    return out[0], out[1]


def sky(t):
    """What the display shows for UTC time t: moon, and for each city whether the sun is up."""
    cities = []
    for name, lat, lon in CITIES:
        r, s = sun_times(t, lat, lon)
        up = (r == "day") or (isinstance(r, float) and r <= t < s) or (isinstance(r, float) and s < r and not s <= t < r)
        cities.append({"city": name, "sunrise": r, "sunset": s, "sun_up": bool(up)})
    return {"moon": moon(t), "cities": cities}


if __name__ == "__main__":
    import json, sys, time
    print(json.dumps(sky(float(sys.argv[1]) if len(sys.argv) > 1 else time.time()), indent=1))
