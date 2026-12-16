"""Compile the Sphinx user guide and stage it for application packaging."""

import argparse
import os
import shutil
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASENAME = "stoner_image"


def _find_compiler(explicit: str | None) -> Path:
    """Find HTML Help Workshop using an override, PATH or its install location."""
    if explicit:
        compiler = Path(explicit).resolve()
        if compiler.name.casefold() != "hhc.exe" or not compiler.is_file():
            raise FileNotFoundError(f"Expected a path to an installed hhc.exe: {explicit}")
        return compiler
    on_path = shutil.which("hhc.exe")
    if on_path:
        return Path(on_path).resolve()
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        directory = os.environ.get(variable)
        if directory:
            compiler = Path(directory) / "HTML Help Workshop" / "hhc.exe"
            if compiler.is_file():
                return compiler
    raise FileNotFoundError("Install HTML Help Workshop or pass --hhc PATH_TO_HHC.EXE.")


def _compiler_workspace() -> tempfile.TemporaryDirectory:
    """Create a writable workspace outside the checkout for HTML Help Workshop."""
    candidates = [Path(tempfile.gettempdir())]
    if local_appdata := os.environ.get("LOCALAPPDATA"):
        candidates.append(Path(local_appdata) / "Temp")
    candidates.append(Path.home())
    for candidate in candidates:
        try:
            parent = candidate.resolve()
            # HTML Help Workshop can drop dot-prefixed components from its paths.
            if parent.is_relative_to(ROOT) or any(part.startswith(".") for part in parent.parts):
                continue
            return tempfile.TemporaryDirectory(prefix="stoner-image-help-", dir=parent)
        except OSError:
            continue
    raise OSError("Set TEMP to a writable directory outside the checkout with no dot-prefixed path components.")


def _build_chm(compiler: Path) -> Path:
    """Compile outside the checkout and replace the bundled CHM after validation."""
    staged = ROOT / "src" / "stoner_image" / "help" / f"{BASENAME}.chm"
    with _compiler_workspace() as temporary:
        work = Path(temporary)
        # The build tools receive fixed arguments without a command shell.
        subprocess.run(  # nosec B603
            [sys.executable, "-m", "sphinx", "-n", "-W", "-b", "htmlhelp", str(ROOT / "docs"), str(work)],
            cwd=work,
            check=True,
        )
        # Run the installed compiler chosen by the build operator with a fixed project filename.
        # nosemgrep: dangerous-subprocess-use-tainted-env-args
        result = subprocess.run([compiler, f"{BASENAME}.hhp"], cwd=work, check=False)  # nosec B603
        compiled = work / f"{BASENAME}.chm"
        # HHC can return 1 on success, so also check the fresh file and its signature.
        if result.returncode not in (0, 1) or not compiled.is_file():
            raise RuntimeError(f"HTML Help compilation failed (exit {result.returncode}).")
        with compiled.open("rb") as stream:
            if stream.read(4) != b"ITSF":
                raise RuntimeError("HTML Help compiler did not produce a valid CHM header.")
        staged.parent.mkdir(parents=True, exist_ok=True)
        # Copy first because the checkout and the compiler workspace may be on different drives.
        with tempfile.TemporaryDirectory(prefix="chm-stage-", dir=staged.parent) as staging:
            pending = Path(staging) / staged.name
            shutil.copyfile(compiled, pending)
            pending.replace(staged)
    return staged


def main() -> None:
    """Run the compiled guide builder from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hhc", help="Path to Microsoft HTML Help Workshop hhc.exe")
    args = parser.parse_args()
    try:
        print(_build_chm(_find_compiler(args.hhc)))
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"CHM build failed: {exc}\n")


if __name__ == "__main__":
    main()
