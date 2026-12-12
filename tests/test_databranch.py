import subprocess

import pytest

from atlas import databranch


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def remote_and_clones(tmp_path):
    remote = tmp_path / "remote.git"
    sh(tmp_path, "git", "init", "-q", "--bare", "-b", "data", str(remote))
    seed = tmp_path / "seed"
    sh(tmp_path, "git", "clone", "-q", str(remote), str(seed))
    for clone in [seed]:
        sh(clone, "git", "config", "user.email", "t@example.org")
        sh(clone, "git", "config", "user.name", "t")
    (seed / "README.md").write_text("data\n")
    sh(seed, "git", "add", "README.md")
    sh(seed, "git", "commit", "-q", "-m", "root")
    sh(seed, "git", "push", "-q", "origin", "HEAD:data")
    clones = []
    for name in ["a", "b"]:
        clone = tmp_path / name
        sh(tmp_path, "git", "clone", "-q", "-b", "data", str(remote), str(clone))
        sh(clone, "git", "config", "user.email", f"{name}@example.org")
        sh(clone, "git", "config", "user.name", name)
        clones.append(clone)
    return remote, clones


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def remote_files(remote):
    out = subprocess.run(
        ["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "data"],
        check=True,
        capture_output=True,
        text=True,
    )
    return set(out.stdout.split())


def test_publish_rebases_over_a_concurrent_push(remote_and_clones):
    remote, (a, b) = remote_and_clones
    write(a, "raw/era5/point=x/normals.parquet", "a")
    write(b, "raw/glofas/point=x/history.parquet", "b")
    assert databranch.publish(a, ["raw/era5"], "era5", sleep=lambda s: None)
    assert databranch.publish(b, ["raw/glofas"], "glofas", sleep=lambda s: None)
    assert {"raw/era5/point=x/normals.parquet", "raw/glofas/point=x/history.parquet"} <= remote_files(remote)


def test_publish_only_stages_its_own_paths(remote_and_clones):
    remote, (a, _) = remote_and_clones
    write(a, "raw/era5/x.parquet", "a")
    write(a, "scratch.txt", "not mine")
    databranch.publish(a, ["raw/era5"], "era5", sleep=lambda s: None)
    files = remote_files(remote)
    assert "raw/era5/x.parquet" in files
    assert "scratch.txt" not in files


def test_publish_with_no_changes_returns_false(remote_and_clones):
    _, (a, _) = remote_and_clones
    assert databranch.publish(a, ["raw/era5"], "nothing", sleep=lambda s: None) is False
    write(a, "raw/era5/x.parquet", "a")
    assert databranch.publish(a, ["raw/era5"], "first", sleep=lambda s: None)
    assert databranch.publish(a, ["raw/era5"], "again", sleep=lambda s: None) is False
