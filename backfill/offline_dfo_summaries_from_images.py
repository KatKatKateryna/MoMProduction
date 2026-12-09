"""
offline_dfo_summaries_from_images.py
    -- DFO summaries of the dates from --start to --end (YYYYMMDD; default:
       up to yesterday, today is never finished), rebuilt from the four
       layer images with the DFO job's own calculation. Only local files are
       read.

    The images are read from DFO/DFO_image and the summaries written to
    DFO/DFO_summary under --out-dir, a root in the production layout
    (default: the folders of production.cfg) -- where
    online_dfo_images_from_host.py writes the images with the same
    --out-dir. An existing summary is kept, unless --overwrite; a date
    without all four images, or today or later, is skipped. The layer
    mosaics and tables are made, and kept, in the DFO job's own folder of the
    date in the Processing folder of production.cfg (DFO_PROC_DIR/<day
    number>), where DFO_process makes them; after the summary the date's
    tiles there are removed (zipped first when dfo_save is on), as
    DFO_process does.

**EXAMPLE** (from the repository root, conda environment active)
    python backfill/offline_dfo_summaries_from_images.py --start 20261030 --end 20261031
    python backfill/offline_dfo_summaries_from_images.py --start 20261030 --overwrite
"""

import argparse
import logging
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from osgeo import gdal  # noqa: E402

import settings  # noqa: E402
from backfill_args import add_date_args, add_output_args, days, point_at  # noqa: E402
import processing.dfo.DFO_tool as dfo  # noqa: E402


def rebuild(adate, overwrite):
    images = {
        flood.replace(" ", "_"): dfo.layer_image(flood, adate)
        for flood in dfo.FLOOD_LAYERS
    }
    missing = [p for p in images.values() if not os.path.exists(p)]
    if missing:
        logging.warning(f"{adate}: skipped, no {missing[0]}")
        return
    summary_csv = os.path.join(settings.DFO_SUM_DIR, f"DFO_{adate}.csv")
    if os.path.exists(summary_csv) and not overwrite:
        logging.info(f"{adate}: kept, {summary_csv}")
        return
    # the DFO job's folder of the date: its day number in the year
    day = datetime.strptime(adate, "%Y%m%d").strftime("%j")
    work = os.path.join(settings.DFO_PROC_DIR, day)
    os.makedirs(work, exist_ok=True)
    cwd = os.getcwd()
    try:
        os.chdir(work)
        vrt_list = []
        for layer, image in images.items():
            # the job's extraction works on <layer>.vrt in the current folder
            vrt = f"{layer}.vrt"
            gdal.BuildVRT(vrt, [image]).FlushCache()
            dfo.dfo_extract_by_watershed(vrt)
            vrt_list.append(vrt)
        # the DFO job's own summary of the four layer tables, then its tiles
        # removed (zipped first when dfo_save is on) as DFO_process does
        dfo.dfo_summary(adate, vrt_list)
        dfo.dfo_zip_and_remove_tiles(adate)
    finally:
        os.chdir(cwd)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[2].strip())
    add_date_args(parser, by_cycle=False)
    add_output_args(parser)
    args = parser.parse_args()
    logging.basicConfig(
        stream=sys.stdout, level=logging.INFO, format=settings.LOG_FORMAT, force=True
    )
    point_at(args.out_dir, ["DFO_IMG_DIR", "DFO_SUM_DIR"])
    os.makedirs(settings.DFO_SUM_DIR, exist_ok=True)
    os.makedirs(settings.DFO_PROC_DIR, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    for adate in days(args.start, args.end):
        if adate >= today:
            logging.warning(f"{adate}: skipped, only dates up to yesterday")
            continue
        try:
            rebuild(adate, args.overwrite)
        except Exception:
            logging.exception(f"failed: {adate}")


if __name__ == "__main__":
    main()
