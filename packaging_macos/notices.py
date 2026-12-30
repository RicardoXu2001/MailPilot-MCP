"""Preserve installed dependency license texts in the application bundle."""
import sys
from importlib.metadata import distributions
from pathlib import Path

with Path("ThirdPartyNotices.txt").open("w", encoding="utf-8") as out:
    for item in sorted(distributions(), key=lambda d: d.name.lower()):
        print(f"\n{item.name} {item.version}\n", file=out)
        for path in item.files or ():
            if path.name.upper().split(".")[0] in {"LICENSE", "COPYING", "NOTICE", "AUTHORS"} and path.locate().is_file():
                print(path.locate().read_text(encoding="utf-8", errors="replace"), file=out)
    for path in (Path(sys.base_prefix) / "lib").glob("python*/LICENSE.txt"):
        print(path.read_text(encoding="utf-8", errors="replace"), file=out)
