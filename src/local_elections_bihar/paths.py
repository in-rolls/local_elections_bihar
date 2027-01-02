"""Every data folder, named once (in-rolls docs/layout.md)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"
RELEASE = DATA / "release"
SEARCH_LOG = DATA / "search_log"
CHECKS = DATA / "checks"

SEC_DOCUMENTS = RAW / "sec_documents"
SEC_SITE = RAW / "sec_bih_nic_in"
SHARAN = RAW / "sharan"
