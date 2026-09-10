"""Path policy: code and small artefacts on the internal SSD (git-friendly),
heavy rasters and frame sequences on the external volume."""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def data_root(require=True) -> str:
    """Resolve the heavy-data root.

    Fails loudly by default. A silent fallback to the internal disk once made a
    detection run read an EMPTY directory and report nothing, when the real
    problem was that the external volume had dropped. Silent degradation is
    worse than a crash. Set GEO_ALLOW_FALLBACK=1 to opt into the old behaviour.
    """
    d = os.environ.get("GEO_DATA")
    if d:
        parent = os.path.dirname(d.rstrip("/")) or "/"
        if not os.path.isdir(parent):
            raise RuntimeError(
                f"GEO_DATA is set to {d!r} but {parent!r} does not exist. "
                "Refusing to silently pick a different location.")
        os.makedirs(d, exist_ok=True)
        return d
    if os.path.isdir("/Volumes/ARCHIVE"):
        d = "/Volumes/ARCHIVE/GEO_DATA"
        os.makedirs(d, exist_ok=True)
        return d
    if require and not os.environ.get("GEO_ALLOW_FALLBACK"):
        raise RuntimeError(
            "external data volume not mounted (/Volumes/ARCHIVE) and GEO_DATA "
            "unset. Refusing to silently use the internal disk -- mount the "
            "drive, or set GEO_ALLOW_FALLBACK=1 to override.")
    d = os.path.join(ROOT, "_data")
    os.makedirs(d, exist_ok=True)
    return d

def project(name: str) -> dict:
    """Directories for one project. work/frames/cache are heavy -> external."""
    d = data_root()
    p = {"code":  os.path.join(ROOT, name),
         "work":  os.path.join(d, name, "work"),
         "frames":os.path.join(d, name, "frames"),
         "cache": os.path.join(d, name, "cache"),
         "out":   os.path.join(ROOT, name, "out")}   # small, keep with code
    for v in p.values():
        os.makedirs(v, exist_ok=True)
    return p
