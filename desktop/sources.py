"""Pinned external and local asset checks and installation."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from . import paths

LOCAL_EXTENSION_BASE_FILES = ("metadata.json", "extension.js")
LOCAL_EXTENSION_FILES = ("metadata.json", "extension.js", "stylesheet.css")


def load_sources() -> dict:
    return json.loads(paths.SOURCES_FILE.read_text(encoding="utf-8"))


def blur_my_shell_uuid() -> str:
    return load_sources()["blur_my_shell"]["uuid"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_local_extension(asset_name: str) -> bool:
    return (paths.EXTENSIONS_DIR / asset_name).is_dir()


def asset_is_current(asset_name: str) -> bool:
    sources = load_sources()
    if asset_name == "tela":
        return (paths.data_dir() / "icons/Tela-dark/index.theme").exists()

    if asset_name == "blur_my_shell":
        expected = sources["blur_my_shell"]
        metadata_path = paths.extension_dir(expected["uuid"]) / "metadata.json"
        if not metadata_path.exists():
            return False
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        return metadata.get("uuid") == expected["uuid"] and metadata.get("version") == expected["version"]

    if is_local_extension(asset_name):
        src_dir = paths.EXTENSIONS_DIR / asset_name
        dst_dir = paths.extension_dir(asset_name)
        for filename in LOCAL_EXTENSION_BASE_FILES:
            src = src_dir / filename
            dst = dst_dir / filename
            if not src.exists() or not dst.exists():
                return False
            if sha256_file(src) != sha256_file(dst):
                return False
        # stylesheet.css may be rendered dynamically per mode by desktop.engine.
        return (dst_dir / "stylesheet.css").is_file()

    raise RuntimeError(f"Unknown asset: {asset_name}")


def missing_assets(asset_names: list[str]) -> list[str]:
    return [name for name in asset_names if not asset_is_current(name)]


def _install_tela(sources: dict) -> None:
    tela = sources["tela"]
    icons_dir = paths.data_dir() / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="eton-desktop-tela-") as tmp:
        repo_dir = Path(tmp) / "Tela"
        print("Downloading the pinned Tela icon theme...")
        subprocess.run(
            ["git", "clone", "--quiet", "--no-checkout", tela["repository"], str(repo_dir)],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(repo_dir), "checkout", "--quiet", "--detach", tela["commit"]],
            check=True,
        )
        subprocess.run(["./install.sh", "-d", str(icons_dir)], cwd=repo_dir, check=True)


def _install_blur_my_shell(sources: dict) -> None:
    expected = sources["blur_my_shell"]
    with tempfile.TemporaryDirectory(prefix="eton-desktop-bms-") as tmp:
        archive_path = Path(tmp) / "blur-my-shell.zip"
        print("Downloading and verifying Blur my Shell...")
        subprocess.run(
            [
                "curl", "--fail", "--location", "--silent", "--show-error",
                "--retry", "3", expected["url"], "-o", str(archive_path),
            ],
            check=True,
        )
        actual_sha = sha256_file(archive_path)
        if actual_sha != expected["sha256"]:
            raise RuntimeError(
                f"Blur my Shell checksum mismatch: expected {expected['sha256']}, got {actual_sha}"
            )
        with zipfile.ZipFile(archive_path) as archive:
            metadata = json.loads(archive.read("metadata.json").decode("utf-8"))
        if metadata.get("uuid") != expected["uuid"] or metadata.get("version") != expected["version"]:
            raise RuntimeError("Extension metadata does not match config/sources.json")
        subprocess.run(["gnome-extensions", "install", "--force", str(archive_path)], check=True)


def _install_local_extension(uuid: str) -> None:
    src_dir = paths.EXTENSIONS_DIR / uuid
    dst_dir = paths.extension_dir(uuid)
    print(f"Installing local extension {uuid}...")
    dst_dir.mkdir(parents=True, exist_ok=True)
    for filename in LOCAL_EXTENSION_BASE_FILES:
        temp = dst_dir / f".{filename}.tmp"
        shutil.copy2(src_dir / filename, temp)
        temp.replace(dst_dir / filename)
    fallback_css = src_dir / "stylesheet.css"
    dst_css = dst_dir / "stylesheet.css"
    if fallback_css.is_file() and not dst_css.exists():
        temp = dst_dir / ".stylesheet.css.tmp"
        shutil.copy2(fallback_css, temp)
        temp.replace(dst_css)


def ensure_assets(asset_names: list[str]) -> bool:
    """Install any missing or outdated assets. Returns True if anything changed."""
    needed = missing_assets(asset_names)
    if not needed:
        return False
    sources = load_sources()
    for name in needed:
        if name == "tela":
            _install_tela(sources)
        elif name == "blur_my_shell":
            _install_blur_my_shell(sources)
        elif is_local_extension(name):
            _install_local_extension(name)
        else:
            raise RuntimeError(f"Unknown asset: {name}")
    return True
