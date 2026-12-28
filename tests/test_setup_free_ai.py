"""Verify installation against small fixtures without touching any real AI files."""
from hashlib import sha256
from io import BytesIO
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from scripts import setup_free_ai as setup


def test_download_verifies_and_reuses_only_matching_files(tmp_path, monkeypatch):
    payload = b"tiny model"
    args = ("sample.gguf", "https://example.test/model", sha256(payload).hexdigest(), len(payload))
    fake = SimpleNamespace(open=lambda url, timeout: BytesIO(payload))
    monkeypatch.setattr(setup, "build_opener", lambda handler: fake)
    with pytest.raises(RuntimeError, match="Could not verify"):
        setup.download(tmp_path, args[0], args[1], "incorrect", args[3])
    assert not list(tmp_path.iterdir())
    model = setup.download(tmp_path, *args)
    monkeypatch.setattr(setup, "build_opener", lambda handler: pytest.fail("Unexpected download"))
    assert setup.download(tmp_path, *args) == model
    model.write_bytes(b"user data")
    with pytest.raises(RuntimeError, match="Unexpected existing"):
        setup.download(tmp_path, *args)
    assert model.read_bytes() == b"user data"


def test_server_install_is_flat_and_preserves_existing_files(tmp_path):
    archive = tmp_path / "sample.zip"
    runtime = tmp_path / "runtime"
    with ZipFile(archive, "w") as package:
        package.writestr("bin/llama-server.exe", b"server")
        package.writestr("bin/llama.dll", b"library")
        package.writestr("bin/LICENSE.txt", b"license")
        package.writestr("../ignored.exe", b"unrelated")
    setup.install_server(archive, runtime)
    setup.install_server(archive, runtime)
    assert sorted(p.name for p in runtime.iterdir()) == ["LICENSE.txt", "llama-server.exe", "llama.dll"]
    assert not (tmp_path / "ignored.exe").exists()
    (runtime / "llama.dll").write_bytes(b"existing library")
    with pytest.raises(RuntimeError, match="Existing runtime differs"):
        setup.install_server(archive, runtime)
    assert (runtime / "llama.dll").read_bytes() == b"existing library"


def test_rejects_insecure_redirect():
    with pytest.raises(RuntimeError, match="insecure"):
        setup.SecureRedirects().redirect_request(None, None, 302, "", {}, "http://example.test/file")
