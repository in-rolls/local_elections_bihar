"""Fetch pages into a raw folder with a receipt for every response."""

import hashlib
import json
import time
from datetime import UTC, datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


def digest(body):
    return hashlib.sha256(body).hexdigest()


class Collector:
    def __init__(self, raw):
        self.raw = raw
        raw.mkdir(parents=True, exist_ok=True)
        self.receipts = raw / "receipts.jsonl"
        self.session = requests.Session()
        self.session.headers["User-Agent"] = (
            "Mozilla/5.0 (compatible; local-elections-bihar research archive)"
        )
        retries = Retry(
            total=3, backoff_factor=2, status_forcelist=[429, 502, 503, 504]
        )
        self.session.mount("http://", HTTPAdapter(max_retries=retries))
        self.session.mount("https://", HTTPAdapter(max_retries=retries))

    def fetch(self, name, url, *, data=None, payload=None):
        path = self.raw / name
        records = (
            [json.loads(line) for line in self.receipts.read_text().splitlines()]
            if self.receipts.exists()
            else []
        )
        for receipt in reversed(records):
            if receipt["file"] == name and receipt["ok"] and path.exists():
                body = path.read_bytes()
                if digest(body) == receipt["sha256"]:
                    return body
        time.sleep(1)
        method = "POST" if data is not None or payload is not None else "GET"
        response = self.session.request(
            method, url, data=data, json=payload, timeout=(20, 90)
        )
        body = response.content
        ok = response.ok and "/Error.aspx" not in response.url
        receipt = {
            "file": name,
            "url": url,
            "response_url": response.url,
            "method": method,
            "parameters": payload
            or {k: v for k, v in (data or {}).items() if not k.startswith("__")},
            "request_body_sha256": digest(str(response.request.body).encode()),
            "retrieved_at_utc": datetime.now(UTC).isoformat(),
            "server_date": response.headers.get("Date"),
            "http_status": response.status_code,
            "content_type": response.headers.get("Content-Type"),
            "sha256": digest(body),
            "bytes": len(body),
            "ok": ok,
        }
        if ok:
            temp = path.with_suffix(path.suffix + ".part")
            temp.write_bytes(body)
            temp.replace(path)
        else:
            receipt["error_body"] = response.text
        with self.receipts.open("a") as handle:
            handle.write(json.dumps(receipt, ensure_ascii=False) + "\n")
        response.raise_for_status()
        if not ok:
            raise ValueError(f"Not a source response: {response.url}")
        print(json.dumps({"file": name, "bytes": len(body)}), flush=True)
        return body
