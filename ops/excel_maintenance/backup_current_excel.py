"""Create a complete, checksum-verified backup for the safe MAX deployment gate."""
from contextlib import ExitStack
from datetime import datetime, timezone
import hashlib
from pathlib import Path
import shutil
import sys

import openpyxl

sys.path.insert(0, "/opt/vladislaw/runtime/current")
from webhook.storage import file_lock


ROOT = Path("/opt/vladislaw/data/excel")
BACKUPS = ROOT / "backups"
SOURCES = (ROOT / "evacuation.xlsx", ROOT / "payroll.xlsx")


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


with ExitStack() as stack:
    for source in SOURCES:
        stack.enter_context(file_lock(source))
    backup_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = BACKUPS / backup_id
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    for source in SOURCES:
        copied = destination / source.name
        shutil.copy2(source, copied)
        if digest(source) != digest(copied):
            raise RuntimeError(f"Backup checksum mismatch: {source.name}")
        book = openpyxl.load_workbook(copied, read_only=True, data_only=False)
        if not book.sheetnames:
            raise RuntimeError(f"Empty workbook: {source.name}")
        book.close()
    print(f"VERIFIED_BACKUP {destination} workbooks={len(SOURCES)}")
