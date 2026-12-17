"""Use the recipient's OS runtime. Changes apply only to a new release directory.

The official Windows NumPy wheel uses a private DLL import name. Restore
the normal MSVCP140.dll imports of the two pinned, unsigned NumPy extensions.
Never copy a Microsoft DLL from the build machine or from the recipient.
"""
import base64
import csv
import hashlib
from pathlib import Path

WIN_IMPORT = b"msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll"
NUMPY = {
    "numpy/_core/_multiarray_umath.cp312-win_amd64.pyd":
        "f3864a0c1d52317877a9d5b48262f89360f7d67854ae68c41bce535f6582209e",
    "numpy/fft/_pocketfft_umath.cp312-win_amd64.pyd":
        "a29b6a1f92268e1ff21e125e713d3221ac8f69cbf212183ec31827ba67a7534b",
}
CMD = r"""@echo off
setlocal
cd /d "%~dp0"
for %%D in (vcruntime140.dll vcruntime140_1.dll msvcp140.dll) do (
  if not exist "%SystemRoot%\System32\%%D" goto needruntime
)
"%~dp0runtime\python.exe" -I -B -c "import numpy" >nul 2>&1
if errorlevel 1 goto checkinstall
"%~dp0runtime\python.exe" -I -B "%~dp0app\portable.py" %*
set "VEIL_RESULT=%ERRORLEVEL%"
if not "%VEIL_RESULT%"=="0" pause
exit /b %VEIL_RESULT%
:checkinstall
echo Python or NumPy could not start. Check that the complete ZIP was extracted.
echo If extraction is complete, install or repair the Visual C++ runtime.
:needruntime
echo VEIL needs Microsoft's current Visual C++ v14 Redistributable for x64.
echo https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist
echo Install the x64 package from Microsoft, then start VEIL again.
pause
exit /b 1
"""


def windows(folder: Path):
    import pefile  # Build host only. See BUILD.md.

    rt = folder / "runtime"
    deps = rt / "Lib/site-packages"
    private = "numpy.libs/" + WIN_IMPORT.decode()
    record, = deps.glob("numpy-*.dist-info/RECORD")
    with record.open(newline="", encoding="utf-8") as f:
        table = {r[0]: r for r in csv.reader(f)}
    if private not in table or not set(NUMPY).issubset(table):
        raise ValueError("Review the source NumPy wheel.")
    # Validate inputs before changing the extracted build payload.
    output = {}
    for name, digest in NUMPY.items():
        buf = (deps / name).read_bytes()
        if hashlib.sha256(buf).hexdigest() != digest:
            raise ValueError("Unexpected NumPy build.")
        with pefile.PE(data=buf) as pe:
            if pe.OPTIONAL_HEADER.DATA_DIRECTORY[4].Size:
                raise ValueError("Refusing to modify a signed file.")
            prev, = [e for e in pe.DIRECTORY_ENTRY_IMPORT if e.dll == WIN_IMPORT]
            offset = pe.get_offset_from_rva(prev.struct.Name)
            if buf.count(WIN_IMPORT) != 1 or buf[offset:offset+len(WIN_IMPORT)] != WIN_IMPORT:
                raise ValueError("Unexpected dependency name.")
            pe.set_bytes_at_offset(offset, b"msvcp140.dll".ljust(len(WIN_IMPORT), b"\0"))
            pe.OPTIONAL_HEADER.CheckSum = pe.generate_checksum()
            out = pe.write()
        with pefile.PE(data=out) as pe:
            if (not pe.verify_checksum() or WIN_IMPORT in out or
                    not any(e.dll == b"msvcp140.dll" for e in pe.DIRECTORY_ENTRY_IMPORT)):
                raise ValueError("NumPy dependency check failed.")
        output[name] = out
    for f in (rt / "vcruntime140.dll", rt / "vcruntime140_1.dll", deps / private):
        if not f.is_file() or f.is_symlink():
            raise ValueError("Unexpected CPython or NumPy package.")
        f.unlink()
    del table[private]
    for name, out in output.items():
        (deps / name).write_bytes(out)
        digest = base64.urlsafe_b64encode(hashlib.sha256(out).digest()).decode().rstrip("=")
        table[name][1:] = ["sha256=" + digest, str(len(out))]
    with record.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(table.values())
    for f in folder.rglob("*"):
        if f.name.lower().startswith(("vcruntime", "msvcp", "concrt")) and f.suffix.lower() == ".dll":
            raise ValueError("Unreviewed Microsoft runtime file.")
    for name in ("Start VEIL.cmd", "Start O-DRM.cmd"):
        (folder / name).write_text(CMD, encoding="ascii", newline="\r\n")


def linux(app: Path):
    # The frozen interpreter uses the ABI-compatible shared libraries of
    # the host. Do not redistribute private copies of GCC shared objects.
    for name in ("libstdc++.so.6", "libgcc_s.so.1"):
        (app / name).unlink(missing_ok=True)
    for f in app.rglob("*"):
        if f.name.startswith(("libstdc++.", "libgcc_s.", "libquadmath.")):
            raise ValueError("Unreviewed GNU runtime file.")
