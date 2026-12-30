"""Write data/release/2001/winners.parquet from the SEC's mukhiya lists.

python -m local_elections_bihar.build.release_2001          # build
python -m local_elections_bihar.build.release_2001 --check  # verify
"""

import argparse
import sys

from local_elections_bihar.build.schema_2001 import TABLES
from local_elections_bihar.common import release
from local_elections_bihar.parse import mukhiya_2001
from local_elections_bihar.paths import RELEASE

OUT = RELEASE / "2001"
CODE = ["build/release_2001.py", "build/schema_2001.py", "parse/mukhiya_2001.py"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        release.write(
            OUT,
            {"winners": mukhiya_2001.table()},
            TABLES,
            CODE,
            year=2001,
            source="sec.bih.nic.in division lists, via the Wayback Machine "
            "(data/raw/sec_bih_nic_in/mukhiya/)",
        )
    release.verify(OUT, TABLES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
