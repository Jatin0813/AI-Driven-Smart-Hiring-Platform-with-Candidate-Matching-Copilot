"""Install the pinned Windows CPU server and model in this project only."""
from hashlib import file_digest
from http.client import HTTPException
from pathlib import Path, PureWindowsPath
import shutil
from tempfile import TemporaryDirectory
from urllib.request import HTTPRedirectHandler, build_opener
from zipfile import BadZipFile, ZipFile


ROOT = Path(__file__).resolve().parents[1] / ".local-ai"
SERVER = (
    "llama-b13171.zip",
    "https://github.com/ggml-org/llama.cpp/releases/download/b13171/llama-b13171-bin-win-cpu-x64.zip",
    "5d91f747a77f5418ba825ec7f6b7a51c31fdbada720a51ad6ba3c3982525fbef",
    25_741_203,
)
MODEL = (
    "qwen2.5-1.5b-instruct-q4_k_m.gguf",
    "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/"
    "91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf",
    "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    1_117_320_736,
)


class SecureRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise RuntimeError("The download redirected to an insecure location.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def download(folder: Path, name: str, url: str, sha256: str, size: int) -> Path:
    target = folder / name
    if target.exists():
        if target.is_symlink() or target.stat().st_size != size or checksum(target) != sha256:
            raise RuntimeError(f"Unexpected existing file at {target}. Move it aside before retrying.")
        print(f"Verified existing {name}.")
        return target
    print(f"Downloading {name} ({size / 1_000_000:.0f} MB)...")
    with TemporaryDirectory(dir=folder) as tmp:
        pending = Path(tmp) / name
        with build_opener(SecureRedirects()).open(url, timeout=90) as response, pending.open("xb") as out:
            while chunk := response.read(1024 * 1024):
                if out.tell() + len(chunk) > size:
                    raise RuntimeError(f"Unexpected download size for {name}.")
                out.write(chunk)
                print(f"\r{out.tell() * 100 // size:3}%  {out.tell() / 1_000_000:.1f} MB", end="", flush=True)
        print()
        if pending.stat().st_size != size or checksum(pending) != sha256:
            raise RuntimeError(f"Could not verify {name}. Please run setup again.")
        # Windows refuses to rename over an existing file, even with concurrent setups.
        pending.rename(target)
    return target


def install_server(archive: Path, runtime: Path) -> None:
    """Stage only the runtime and licenses, ignoring all archive directory names."""
    with TemporaryDirectory(dir=runtime.parent) as tmp, ZipFile(archive) as package:
        stage = Path(tmp) / "runtime"
        stage.mkdir()
        for entry in package.infolist():
            name = PureWindowsPath(entry.filename).name
            lower = name.lower()
            if entry.is_dir() or not (lower == "llama-server.exe" or lower.endswith(".dll")
                                     or lower.startswith(("license", "notice", "copying", "copyright"))):
                continue
            if ":" in name or name != name.rstrip(". ") or (stage / name).exists():
                raise RuntimeError("Unexpected or duplicate runtime file.")
            with package.open(entry) as src, (stage / name).open("xb") as dest:
                shutil.copyfileobj(src, dest)
        if not (stage / "llama-server.exe").is_file() or not any(stage.glob("*.dll")):
            raise RuntimeError("The Windows AI runtime is incomplete.")
        if runtime.exists():
            for item in stage.iterdir():
                existing = runtime / item.name
                if not existing.is_file() or existing.is_symlink() or checksum(existing) != checksum(item):
                    raise RuntimeError(f"Existing runtime differs. Move {runtime} aside before trying again.")
        else:
            stage.rename(runtime)


def main() -> None:
    print("Free interview AI setup for Windows. The first download uses about 1.15 GB.")
    ROOT.mkdir(exist_ok=True)
    if ROOT.resolve() != ROOT:
        raise RuntimeError("Use a local .local-ai directory inside this project.")
    install_server(download(ROOT, *SERVER), ROOT / "runtime")
    print("Windows AI server verified.")
    download(ROOT, *MODEL)
    print("Ready. Stop the running project with Ctrl+C and reopen Start-My-Project.cmd.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, HTTPException, BadZipFile, RuntimeError) as error:
        raise SystemExit(f"Free AI setup could not finish. {error}") from error
