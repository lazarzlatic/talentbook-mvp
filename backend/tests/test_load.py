"""NFR-02: "Nađi tim" answers in under 1 s with 10,000 people and 2,000 sites (own database, ~25 s).

Skip with SKIP_LOAD_TEST=1 (e.g. on a slow laptop while iterating)."""

import json
import os
import subprocess
import sys

import pytest

from tests.test_seed import BACKEND, TEST_URL, _conn

LOAD_URL = TEST_URL.rsplit("/", 1)[0] + "/talent_loadtest"


@pytest.mark.skipif(os.environ.get("SKIP_LOAD_TEST") == "1", reason="SKIP_LOAD_TEST=1")
def test_search_under_one_second_at_10k_people_2k_sites():
    with _conn("postgres") as c:
        c.execute("DROP DATABASE IF EXISTS talent_loadtest WITH (FORCE)")
        c.execute("CREATE DATABASE talent_loadtest")
    r = subprocess.run([sys.executable, "-m", "app.loadtest"], cwd=BACKEND, env={**os.environ, "DATABASE_URL": LOAD_URL},
                       capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stderr[-3000:]
    res = json.loads(r.stdout.strip().splitlines()[-1])
    print(res)
    assert res["people"] == 10_000 and res["sites"] == 2_000
    assert res["results_min"] > 50  # the searches really rank many sites
    assert res["max_s"] < 1.0, res
