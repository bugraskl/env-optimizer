from envopt import runtimes


def sdk(root, name, version):
    path = root / name
    path.mkdir(parents=True)
    (path / "version").write_text(version, encoding="utf-8")
    return path


def test_fvm_sdk_versions_and_redundant_patches(tmp_path, monkeypatch):
    monkeypatch.setattr(runtimes, "HOME", str(tmp_path))
    monkeypatch.delenv("FVM_CACHE_PATH", raising=False)
    root = tmp_path / "fvm" / "versions"
    old = sdk(root, "3.24.1", "3.24.1\n")
    sdk(root, "3.24.5", "3.24.5\n")
    sdk(root, "3.27.0", "3.27.0\n")
    found = runtimes._Found()
    runtimes._flutter(found)
    items = list(found.items.values())
    assert len(items) == 3
    assert all(item.tool == "flutter" and item.source == "fvm" for item in items)
    runtimes.analyze(items)
    assert found.items[runtimes.key(str(old))].status == "redundant"
    assert sorted(item.status for item in items) == ["ok", "ok", "redundant"]
    assert found.items[runtimes.key(str(old))].fix == ["fvm", "remove", "3.24.1"]


def test_custom_fvm_cache_and_channel_selector(tmp_path, monkeypatch):
    monkeypatch.setattr(runtimes, "HOME", str(tmp_path / "home"))
    root = tmp_path / "custom cache"
    monkeypatch.setenv("FVM_CACHE_PATH", str(root))
    sdk(root, "stable", "3.27.0")
    sdk(tmp_path / "home" / "fvm" / "versions", "3.24.1", "3.24.1")
    found = runtimes._Found()
    runtimes._flutter(found)
    assert len(found.items) == 1
    item = next(iter(found.items.values()))
    assert item.version == "3.27.0"
    assert item.fix == ["fvm", "remove", "stable"]


def test_fvm_skips_links_incomplete_and_invalid_sdks(tmp_path, monkeypatch):
    monkeypatch.setenv("FVM_CACHE_PATH", str(tmp_path))
    good = sdk(tmp_path, "3.27.0", "3.27.0")
    sdk(tmp_path, "bad", "not a version")
    (tmp_path / "incomplete").mkdir()
    (tmp_path / "file").write_text("3.24.1")
    # Mock link detection so this also exercises Windows junction handling.
    sdk(tmp_path, "alias", "3.27.0")
    monkeypatch.setattr(runtimes, "is_link", lambda path: path.endswith("alias"))
    found = runtimes._Found()
    runtimes._flutter(found)
    assert list(found.items) == [runtimes.key(str(good))]


def test_flutter_is_included_in_the_full_runtime_survey(tmp_path, monkeypatch):
    monkeypatch.setenv("FVM_CACHE_PATH", str(tmp_path))
    sdk(tmp_path, "3.27.0", "3.27.0")
    for name in ("_managers", "_python", "_node", "_go", "_rust", "_dotnet", "_java", "_ruby", "_android"):
        monkeypatch.setattr(runtimes, name, lambda *args: None)
    items = runtimes.find_all(None)
    assert [(item.tool, item.version) for item in items] == [("flutter", "3.27.0")]
