import pytest

from atlas import db


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def con(data_dir):
    db.init()
    with db.connect() as connection:
        yield connection
