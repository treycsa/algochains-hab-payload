"""Where one place is as seen from another. A place is (latitude, longitude, metres above sea level)."""
import math


def seen(a, b):
    """Metres to the east, to the north and up from a to b, in a straight line on the WGS84 ellipsoid. Heights above sea level
    are fine: at both ends they are off by the same few tens of metres."""
    def xyz(lat, lon, up):
        lat, lon, e2 = math.radians(lat), math.radians(lon), 0.0066943799901413165
        n = 6378137 / math.sqrt(1 - e2 * math.sin(lat) ** 2)
        return (n + up) * math.cos(lat) * math.cos(lon), (n + up) * math.cos(lat) * math.sin(lon), (n * (1 - e2) + up) * math.sin(lat)
    x, y, z = (q - p for p, q in zip(xyz(*a), xyz(*b)))
    lat, lon = math.radians(a[0]), math.radians(a[1])
    out = x * math.cos(lon) + y * math.sin(lon)                       # away from the earth's axis
    return y * math.cos(lon) - x * math.sin(lon), z * math.cos(lat) - out * math.sin(lat), out * math.cos(lat) + z * math.sin(lat)


def distance(a, b):
    return math.hypot(*seen(a, b))
