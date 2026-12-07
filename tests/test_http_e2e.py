"""Native HTTP proof with a local synthetic server, never a provider substitute claim."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit

from test_api import GEO, STATE

from aircraft_tracker.cli import main
from aircraft_tracker.models import Aeroplane
from aircraft_tracker.storage import JSONSaver


def test_real_http_cli_and_json_roundtrip_with_explicit_endpoints(tmp_path, capsys):
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            received.append((self.path, dict(self.headers)))
            body = (GEO if urlsplit(self.path).path == "/search"
                    else {"time": 100, "states": [STATE]})
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever)
    worker.start()
    root = f"http://127.0.0.1:{server.server_port}"
    path = tmp_path / "saved.json"
    store = JSONSaver(path)
    store.add_aeroplane(Aeroplane("PREVIOUS", "Canada", 200, 20000, icao24="abc002"))
    try:
        result = main(["--live", "--nominatim-url", root + "/search",
                       "--opensky-url", root + "/states",
                       "--country", "Canada", "--top", "5", "--registrations", "Canada",
                       "--altitude-range", "0 - 20000", "--cache", str(tmp_path / "cache.json"),
                       "--store", str(path)])
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()
    assert result == 0
    assert not worker.is_alive()
    assert len(received) == 2
    assert parse_qs(urlsplit(received[1][0]).query)["lamin"] == ["41.6765597"]
    assert all("Authorization" not in headers for _, headers in received)
    assert len(JSONSaver(path).get_aeroplanes()) == 2
    text = capsys.readouterr().out
    assert "SYNTH1" in text and "PREVIOUS" not in text
