"""accuracy.py on the synthetic 580 m mosaics (out/mosaics580, reflected outwards from the 500 m ones), with its
own baseline reference (out/ref580) and outputs (out/accuracy580). The reflected content is still imagery, so
agreement with the baseline on it is a fair check of window-selection changes at the app's radius (580 m),
where the scan circle covers less of the square mosaic. Same arguments as accuracy.py (use --skip-ufmg: UFMG
does not depend on the mosaics).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

common.MOSAICS = common.OUT / "mosaics580"
common.REF = common.OUT / "ref580"
common.ACC = common.OUT / "accuracy580"
import accuracy  # noqa: E402

if __name__ == "__main__":
    accuracy.main()
