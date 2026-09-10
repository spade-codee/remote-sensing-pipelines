# QGIS 3.44 headless environment (macOS app bundle).
# Usage:  source ~/Desktop/GEO/env.sh   then use $QPY
QGIS_APP=/Applications/QGIS.app
_P="$QGIS_APP/Contents/Resources/python3.11"     # dir name lags the 3.12 interpreter

unset PYTHONHOME                                  # bundle uses a FLAT stdlib layout
export PYTHONPATH="$_P:$_P/lib-dynload:$_P/site-packages"
export PROJ_DATA="$QGIS_APP/Contents/Resources/qgis/proj"
export PROJ_LIB="$PROJ_DATA"                      # PROJ<9 fallback
export GDAL_DATA="$QGIS_APP/Contents/Resources/qgis/gdal"
export QGIS_PREFIX_PATH="$QGIS_APP/Contents/MacOS"
export QT_QPA_PLATFORM=offscreen                  # headless rendering

# cloud-native raster tuning: never pull a whole scene
export GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR
export CPL_VSIL_CURL_ALLOWED_EXTENSIONS=.tif,.tiff,.jp2,.vrt
export GDAL_HTTP_MAX_RETRY=5
export GDAL_HTTP_RETRY_DELAY=3
export GDAL_HTTP_MULTIPLEX=YES
export GDAL_HTTP_VERSION=2
export VSI_CACHE=TRUE
export VSI_CACHE_SIZE=100000000
export GDAL_CACHEMAX=512

export QPY="$QGIS_APP/Contents/MacOS/python3.12"
export QGIS_PROCESS="$QGIS_APP/Contents/MacOS/qgis_process"
export GEO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"

# Heavy data (rasters, PNG frame sequences) lives on the external volume.
# exFAT: no symlinks, no POSIX perms -- so we point at it by variable, not by link.
if [ -d /Volumes/ARCHIVE ]; then
  export GEO_DATA=/Volumes/ARCHIVE/GEO_DATA
else
  export GEO_DATA="$GEO_ROOT/_data"     # fallback to internal disk
  echo "warn: /Volumes/ARCHIVE not mounted -- using internal disk ($GEO_DATA)" >&2
fi
mkdir -p "$GEO_DATA"
export GDAL_CACHEMAX=1024
export CPL_TMPDIR="$GEO_DATA/tmp"; mkdir -p "$CPL_TMPDIR"
