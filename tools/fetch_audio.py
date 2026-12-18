"""Re-creates the independent benchmark holdout files under .agents/holdout/.

Needs the optional dependency remotezip (pip install remotezip). Only the requested
members are fetched from the DCASE 2020 Task 2 development archives (CC BY-NC-SA 4.0).
Run from anywhere: python tools/fetch_audio.py
"""
from pathlib import Path
import sys

URL = "https://zenodo.org/records/3678171/files/dev_data_{asset}.zip"
ASSETS = ("fan", "pump")
KINDS = ("normal", "anomaly")
INDEXES = range(20, 28)
OUT = Path(__file__).resolve().parent.parent / ".agents" / "holdout"


def main():
    try:
        from remotezip import RemoteZip
    except ImportError:
        sys.exit("remotezip is required. Install it with: pip install remotezip")
    for asset in ASSETS:
        with RemoteZip(URL.format(asset=asset)) as archive:
            names = set(archive.namelist())
            for kind in KINDS:
                for index in INDEXES:
                    member = f"{asset}/test/{kind}_id_00_{index:08}.wav"
                    target = OUT / member
                    if target.exists():
                        continue
                    if member not in names:
                        print("missing in archive", member)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.read(member))
                    print("wrote", target)


if __name__ == "__main__":
    main()
