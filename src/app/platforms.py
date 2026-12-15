"""Turn IGDB platform names into the few systems you filter games by."""

OS_CHOICES = [
    ("windows", "Windows"),
    ("linux", "Linux"),
    ("macos", "macOS"),
    ("playstation", "PlayStation"),
    ("xbox", "Xbox"),
    ("nintendo", "Nintendo"),
    ("mobile", "Mobile"),
    ("web", "Web"),
]
OS_LABEL = dict(OS_CHOICES)
_RULES = [
    ("windows", ("windows", "dos")),
    ("linux", ("linux", "steamos")),
    ("macos", ("mac", "os x")),
    ("playstation", ("playstation", "psp", "ps vita")),
    ("xbox", ("xbox",)),
    ("nintendo", ("nintendo", "switch", "wii", "game boy", "gamecube", "3ds")),
    ("mobile", ("ios", "android", "iphone")),
    ("web", ("web browser",)),
]


def buckets(names):
    """Return the system keys for a list (or comma string) of platform names."""
    if isinstance(names, str):
        names = names.split(",")
    found = set()
    for name in names:
        low = str(name).lower()
        found.update(key for key, words in _RULES if any(w in low for w in words))
    return [key for key, _label in OS_CHOICES if key in found]


def pack(keys):
    """Store keys as ',windows,linux,' so a plain contains filter works."""
    return f",{','.join(keys)}," if keys else ""


def labels(packed):
    """Return display labels for a packed value."""
    return [OS_LABEL[k] for k in packed.strip(",").split(",") if k in OS_LABEL]
