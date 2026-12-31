from collections import Counter
from pathlib import Path

import pytest
from cadet import CadreClient
from httpx2 import Client, MockTransport, Request, Response

from jobs import mysociety_ep
from jobs.mysociety_ep import Job, fetch


def test_files_of_one_commit_are_cached_apart(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(mysociety_ep, "CACHE", tmp_path)

    def serve(req: Request) -> Response:
        return Response(200, json={"path": req.url.path})

    transport = MockTransport(serve)
    with (
        CadreClient("http://cadre", "test", transport=transport) as cadre,
        Client(transport=transport) as http,
    ):
        job = Job(cadre, http, "2026-12-30", "2006-12-30", Counter())
        for country in ("Comoros", "Djibouti", "Comoros"):
            path = f"data/{country}/Assembly/ep-popolo-v1.0.json"
            assert fetch(job, path, "9a75c94")["path"].endswith(path)
