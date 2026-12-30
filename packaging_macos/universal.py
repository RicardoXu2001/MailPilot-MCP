"""Join matching macOS wheels, then audit every bundled Mach-O slice."""
import importlib.metadata as md
from pathlib import Path
import subprocess
import sys
import tempfile


def arch(path):
    return set(subprocess.check_output(["lipo", "-archs", str(path)], text=True).split())


def merge():
    assert sys.prefix != sys.base_prefix, "Build in a dedicated virtualenv"
    assert {"arm64", "x86_64"} <= arch(Path(sys.base_prefix) / "Python")
    thin = {}
    for dist in md.distributions():
        if dist.name.lower() == "pillow":
            continue  # Build-only tool, excluded by PyInstaller.
        for file in dist.files or ():
            if file.suffix not in {".so", ".dylib"}:
                continue
            binary = file.locate()
            if binary.is_file() and "arm64" not in arch(binary):
                thin.setdefault(f"{dist.name}=={dist.version}", []).append((binary, file))
    print("Native components to merge:", list(thin), flush=True)
    if not thin:
        return
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-deps",
                        "--target", tmp, "--platform", "macosx_15_0_arm64",
                        "--only-binary=:all:", *thin], check=True)
        for entries in thin.values():
            for intel, rel in entries:
                arm = Path(tmp) / rel
                assert arm.is_file() and "arm64" in arch(arm), rel
                combined = intel.with_name(intel.name + ".combined")
                if "x86_64" in arch(arm):
                    subprocess.run(["lipo", str(arm), "-thin", "arm64", "-output", str(arm)+".thin"], check=True)
                    arm = Path(str(arm)+".thin")
                subprocess.run(["lipo", "-create", str(intel), str(arm), "-output", str(combined)], check=True)
                combined.replace(intel)
                subprocess.run(["codesign", "--force", "--sign", "-", str(intel)], check=True)


def audit(bundle):
    count = 0
    for f in bundle.rglob("*"):
        if f.is_symlink() or not f.is_file():
            continue
        with f.open("rb") as src:
            header = src.read(4)
        if header in (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"):
            assert {"arm64", "x86_64"} <= arch(f), str(f)
            count += 1
    print("Verified arm64 and x86_64 slices:", count, flush=True)
    assert count > 10


if __name__ == "__main__":
    audit(Path(sys.argv[1])) if sys.argv[1:] else merge()
