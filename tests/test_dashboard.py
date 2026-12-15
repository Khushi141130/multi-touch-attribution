import importlib.util
import threading
import urllib.request
from pathlib import Path

import pytest

from mta.dashboard import render
from mta.pipeline import run

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def outputs(scenario, tmp_path_factory):
    out = tmp_path_factory.mktemp("outputs")
    run(scenario, n_users=5_000, seed=11, out_dir=out, verbose=False)
    return out


@pytest.fixture(scope="module")
def serve_module():
    spec = importlib.util.spec_from_file_location("serve", ROOT / "serve.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_dashboard_page_has_results(outputs):
    page = render(outputs)
    assert "5,000" in page
    assert "Budget plan" in page
    assert 'src="charts/1_attribution_by_model.png' in page
    assert "Re-run with different settings" in page


def test_server_routes(outputs, serve_module, monkeypatch):
    monkeypatch.setattr(serve_module, "OUT", outputs)
    server = serve_module.make_server("127.0.0.1", 0)
    # make_server binds the handler to OUT at creation time; rebuild it for the temp folder.
    server.RequestHandlerClass.keywords["directory"] = str(outputs)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        assert urllib.request.urlopen(f"{base}/health").read() == b"ok"
        assert b"Budget plan" in urllib.request.urlopen(f"{base}/").read()
        assert urllib.request.urlopen(f"{base}/charts/3_budget_plan.png").status == 200
        bad = urllib.request.urlopen(f"{base}/run?users=10").read().decode()
        assert "users must be between" in bad
    finally:
        server.shutdown()
        server.server_close()
