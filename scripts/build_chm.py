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


def _build_chm(compiler: Path) -> Path:
    """Build fresh Sphinx output and replace the bundled CHM after validation."""
    output = ROOT / "docs" / "_build" / "htmlhelp"
    output.mkdir(parents=True, exist_ok=True)
    staged = ROOT / "src" / "stoner_image" / "help" / f"{BASENAME}.chm"
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        work = Path(temporary)
        # The build tools receive fixed arguments without a command shell.
        subprocess.run(  # nosec B603
            [sys.executable, "-m", "sphinx", "-n", "-W", "-b", "htmlhelp", str(ROOT / "docs"), str(work)],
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
        compiled.replace(staged)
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
