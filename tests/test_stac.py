import pytest

import stac


@pytest.mark.parametrize("given, expected", [
    ("2022-10-13", "2022-10-13T00:00:00Z/2022-10-13T23:59:59Z"),
    ("2022-09-15/2022-10-31", "2022-09-15T00:00:00Z/2022-10-31T23:59:59Z"),
    ("2022-10-13/..", "2022-10-13T00:00:00Z/.."),
    ("2022-10-13T05:30:00Z", "2022-10-13T05:30:00Z"),
])
def test_rfc3339(given, expected):
    assert stac._rfc3339(given) == expected


class Reply:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def raise_for_status(self):
        pass

    def json(self):
        return self.body


def test_search_follows_pages_and_stops_at_max_items(monkeypatch):
    sent = []

    def post(url, json, timeout):
        sent.append(json)
        n = len(sent)
        return Reply({"features": [{"id": f"{n}a"}, {"id": f"{n}b"}],
                      "links": [{"rel": "next", "href": url, "body": {"token": f"t{n}"}}]})

    monkeypatch.setattr(stac._session, "post", post)
    items = stac.search("https://example.test/", ["s1"], max_items=3)
    assert [i["id"] for i in items] == ["1a", "1b", "2a"]
    assert sent[1]["token"] == "t1" and sent[1]["collections"] == ["s1"]


def test_sign_retries_a_transient_error(monkeypatch):
    replies = [Reply({}, 504), Reply({"href": "signed"})]
    monkeypatch.setattr(stac._session, "get", lambda *a, **k: replies.pop(0))
    monkeypatch.setattr(stac.time, "sleep", lambda s: None)
    assert stac.sign("https://x.blob.core.windows.net/a.tif") == "signed"
