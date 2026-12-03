import pytest

from onehealth import config, pipeline, store, synth
from onehealth.review import simulate_reviews
from onehealth.vault import Vault


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Build a full synthetic dataset once per test session in a temp dir."""
    d = tmp_path_factory.mktemp("data")
    config.DATA_DIR = d
    ds = synth.generate(seed=7, n_patients=4000)
    synth.write(ds, d / "export")
    stats = pipeline.run(ds, d)
    db = store.connect(d / "analytics.db")
    vault = Vault(d / "vault.db")
    simulate_reviews(db, vault, ds.truth, {"C1"})
    return {"dir": d, "ds": ds, "db": db, "vault": vault, "stats": stats}
