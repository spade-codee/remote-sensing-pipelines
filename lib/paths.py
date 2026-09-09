"""Path policy: code and small artefacts on the internal SSD (git-friendly),
heavy rasters and frame sequences on the external volume."""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def data_root() -> str:
    d = os.environ.get("GEO_DATA")
    if not d:
        d = "/Volumes/ARCHIVE/GEO_DATA" if os.path.isdir("/Volumes/ARCHIVE") \
            else os.path.join(ROOT, "_data")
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
