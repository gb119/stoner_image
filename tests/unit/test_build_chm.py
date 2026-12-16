"""Test temporary compilation and atomic staging of the offline guide."""

import subprocess
import sys
import tempfile

import pytest

from scripts import build_chm


@pytest.mark.parametrize("unsafe_temp", ["inside-checkout", "dot-prefixed"])
def test_compiles_outside_checkout_and_stages_verified_guide(monkeypatch, tmp_path, unsafe_temp):
    """Compile in a safe temporary directory before replacing the bundled guide."""
    checkout = tmp_path / "checkout" if unsafe_temp == "inside-checkout" else tmp_path / ".sources" / "checkout"
    configured = checkout / "temp" if unsafe_temp == "inside-checkout" else tmp_path / ".cache"
    configured.mkdir(parents=True)
    (checkout / "docs").mkdir(parents=True, exist_ok=True)
    local_appdata = tmp_path / "local-app-data"
    fallback = local_appdata / "Temp"
    fallback.mkdir(parents=True)
    monkeypatch.setattr(build_chm, "ROOT", checkout)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(configured))
    monkeypatch.setenv("LOCALAPPDATA", str(local_appdata))
    compiler = tmp_path / "hhc.exe"
    built_guide = b"ITSF freshly compiled guide"
    calls = []

    def run(args, *, cwd, check):
        """Record each build command and emulate a successful compiler run."""
        calls.append((args, cwd, check))
        if args[0] == compiler:
            (cwd / "stoner_image.chm").write_bytes(built_guide)
            return subprocess.CompletedProcess(args, 1)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(build_chm.subprocess, "run", run)
    staged = build_chm._build_chm(compiler)

    sphinx, workspace, checked = calls[0]
    assert workspace.parent == fallback
    assert not workspace.exists()
    assert sphinx[:3] == [sys.executable, "-m", "sphinx"]
    assert sphinx[-2:] == [str(checkout / "docs"), str(workspace)]
    assert checked
    assert calls[1] == ([compiler, "stoner_image.hhp"], workspace, False)
    assert staged == checkout / "src" / "stoner_image" / "help" / "stoner_image.chm"
    assert staged.read_bytes() == built_guide
    assert list(staged.parent.iterdir()) == [staged]


def test_invalid_compiler_output_leaves_bundled_guide_in_place(monkeypatch, tmp_path):
    """Preserve the old guide when the compiler produces an invalid file."""
    checkout = tmp_path / "checkout"
    old_guide = checkout / "src" / "stoner_image" / "help" / "stoner_image.chm"
    old_guide.parent.mkdir(parents=True)
    old_guide.write_bytes(b"ITSF existing guide")
    monkeypatch.setattr(build_chm, "ROOT", checkout)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    compiler = tmp_path / "hhc.exe"

    def run(args, *, cwd, check):
        """Emulate a zero exit code with a corrupt output file."""
        if args[0] == compiler:
            (cwd / "stoner_image.chm").write_bytes(b"not a CHM file")
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(build_chm.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="valid CHM header"):
        build_chm._build_chm(compiler)
    assert old_guide.read_bytes() == b"ITSF existing guide"
    assert list(old_guide.parent.iterdir()) == [old_guide]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "--pdb"]))
