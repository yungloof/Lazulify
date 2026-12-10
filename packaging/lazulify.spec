# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller recipe for the Windows build of Lazulify.

Run it through ``packaging/build.ps1``. It produces ``dist/Lazulify/Lazulify.exe``: one folder
(it starts faster than one file, which would unpack itself on every launch) and no console.

Set ``LAZULIFY_BUILD_CONSOLE=1`` (``build.ps1 -Console``) for a diagnostic twin with a terminal,
``dist/Lazulify-console``, where a start-up traceback can be read.
"""

import os
import re
import shutil
import sys
import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

if sys.platform != "win32":
    raise SystemExit("Esta receita empacota o Lazulify so para Windows.")

from PyInstaller.utils.win32.versioninfo import (  # noqa: E402
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

HERE = Path(SPECPATH).resolve()  # noqa: F821 - injected by PyInstaller
ROOT = HERE.parent
WEB = ROOT / "lazulify" / "web"
ICON = WEB / "icon.ico"

CONSOLE = os.environ.get("LAZULIFY_BUILD_CONSOLE") == "1"
NAME = "Lazulify-console" if CONSOLE else "Lazulify"
VERSION = re.search(
    r'^__version__\s*=\s*"([^"]+)"', (ROOT / "lazulify" / "__init__.py").read_text("utf-8"), re.M
).group(1)

if not (WEB / "index.html").is_file():
    raise SystemExit(
        "lazulify/web/index.html nao existe: compile a interface (npm run build em frontend) "
        "antes de empacotar."
    )
if not ICON.is_file():
    raise SystemExit("lazulify/web/icon.ico nao existe (scripts/make_icon.py gera o icone).")


# ---------------------------------------------------------------------------------- contents
# SpotAPI resolves its public names lazily (``spotapi.__getattr__`` calls import_module), so
# static analysis sees none of its modules. Take them all, minus the optional programs that
# ship inside the package (terminal UI, studio, MCP server) and need libraries Lazulify lacks.
_SPOTAPI_EXTRAS = (
    "spotapi.__main__",
    "spotapi._connect",
    "spotapi._demo",
    "spotapi._studio",
    "spotapi.cli",
    "spotapi.mcp",
)
hiddenimports = collect_submodules(
    "spotapi", filter=lambda name: not name.startswith(_SPOTAPI_EXTRAS)
)

# The interface, exactly where lazulify.config.WEB_DIR looks for it: beside the package.
datas = [(str(WEB), "lazulify/web")]
# spotapi.status reads its own version with importlib.metadata to name itself to Spotify.
datas += copy_metadata("spotapi")

# pywebview's own hook (webview/__pyinstaller) brings webview/lib (WebView2 and the WinForms
# interop DLLs) and webview/js; pythonnet's and the contrib hooks bring Python.Runtime.dll
# and clr_loader's ClrLoader.dll. Nothing to add here for them.

excludes = [
    # Back ends of pywebview for other systems or for libraries that are not installed.
    "webview.platforms.android",
    "webview.platforms.cef",
    "webview.platforms.cocoa",
    "webview.platforms.gtk",
    "webview.platforms.qt",
    # Never part of the running app.
    "tkinter",
    "_tkinter",
    "pytest",
    "_pytest",
    "pip",
    "setuptools",
    "pkg_resources",
    "PyInstaller",
    # Standard library the dependency scan drags in and nothing here runs: the process pool
    # behind concurrent.futures (and the start-up hook PyInstaller adds for it), cffi's
    # compiler driver, the help() texts, the pure-Python twin of _decimal, FTP for urllib.
    "multiprocessing",
    "xmlrpc",
    "distutils",
    "_osx_support",
    "_aix_support",
    "pydoc_data",
    "_pydecimal",
    "ftplib",
    "rlcompleter",
]


def _version_resource() -> VSVersionInfo:
    """What Windows shows in the file's Properties and in the Task Manager."""
    numbers = tuple(([int(part) for part in re.findall(r"\d+", VERSION)] + [0, 0, 0, 0])[:4])
    strings = [
        StringStruct("FileDescription", "Lazulify"),
        StringStruct("FileVersion", VERSION),
        StringStruct("InternalName", "Lazulify"),
        StringStruct("LegalCopyright", "GPL-3.0-or-later"),
        StringStruct("OriginalFilename", f"{NAME}.exe"),
        StringStruct("ProductName", "Lazulify"),
        StringStruct("ProductVersion", VERSION),
    ]
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            StringFileInfo([StringTable("041604B0", strings)]),
            VarFileInfo([VarStruct("Translation", [0x0416, 1200])]),
        ],
    )


a = Analysis(  # noqa: F821
    [str(HERE / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    # Bytecode without docstrings and asserts: less to read and unpack at every start. Checked
    # in pywebview, SpotAPI, aiohttp, pythonnet and clr_loader: none reads a docstring at run
    # time (only SpotAPI's excluded cli/mcp do) and their few asserts only narrow types.
    optimize=2,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=NAME,
    icon=str(ICON),
    version=_version_resource(),
    console=CONSOLE,
    debug=False,
    strip=False,
    upx=False,  # compressed binaries start slower and upset antivirus scanners
    disable_windowed_traceback=False,
    contents_directory="_internal",
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name=NAME,
)


# ---------------------------------------------------------------------------------- licenses
# The folder is meant to be handed to other people, so it carries Lazulify's license and the
# license files of everything bundled with it.
def _requirements() -> list[str]:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    return [*project["dependencies"], *project["optional-dependencies"]["desktop"]]


def _bundled_distributions() -> list[metadata.Distribution]:
    """Lazulify's dependencies and theirs, as installed in the build environment."""
    found: dict[str, metadata.Distribution] = {}
    pending = [Requirement(line) for line in _requirements()]
    while pending:
        requirement = pending.pop()
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            continue
        key = re.sub(r"[-_.]+", "-", requirement.name).lower()
        if key in found:
            continue
        try:
            found[key] = metadata.distribution(requirement.name)
        except metadata.PackageNotFoundError:
            continue
        pending += [Requirement(line) for line in found[key].requires or []]
    return [found[key] for key in sorted(found)]


def _copy_licenses(target: Path) -> None:
    shutil.copyfile(ROOT / "LICENSE", target / "LICENSE.txt")
    notices = target / "licenses"
    wanted = re.compile(r"(?i)^(licen[cs]e|copying|notice|authors)")
    for dist in _bundled_distributions():
        for entry in dist.files or []:
            if not entry.parts[0].endswith(".dist-info") or not wanted.match(entry.name):
                continue
            # Keep sub-folders (aiohttp ships its vendored llhttp license in one).
            inner = [part for part in entry.parts[1:] if part != "licenses"]
            copy = notices.joinpath(f"{dist.metadata['Name']}-{dist.version}", *inner)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(entry.locate(), copy)
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        folder = notices / f"Python-{sys.version.split()[0]}"
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(python_license, folder / "LICENSE.txt")


_copy_licenses(Path(DISTPATH) / NAME)  # noqa: F821
