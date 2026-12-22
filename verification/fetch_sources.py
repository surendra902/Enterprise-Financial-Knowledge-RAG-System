"""Fetch the approved SEC evidence set once per URL, keeping raw documents private."""

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .ingest_originals import HERE, require

DATA = Path(os.environ.get("FINRAG_DATA_DIR", ".finrag/originals"))
LIVE = DATA / "live"


def fetch():
    docs = json.loads((HERE / "sec_evidence.json").read_text(encoding="utf8"))["documents"]
    identity = os.environ["EDGAR_IDENTITY"]
    require(re.fullmatch(r".+\s+[^@\s]+@[^@\s]+\.[^@\s]+", identity), "Set EDGAR_IDENTITY")
    with httpx.Client(headers={"User-Agent": identity}, timeout=45) as client:
        for key, doc in docs.items():
            urls = [doc["url"], doc["filing_detail"], doc["cover"]]
            urls.extend(r["rendered"] for r in doc["reports"].values())
            for url in urls:
                path = urlsplit(url).path
                require(
                    url == "https://www.sec.gov" + path
                    and re.fullmatch(r"/Archives/edgar/data/\d+/\d+/[\w-]+\.htm", path),
                    "untrusted URL",
                )
                time.sleep(0.6)
                response = client.get(url)
                print(
                    key,
                    path.rsplit("/", 1)[1],
                    response.status_code,
                    len(response.content),
                    flush=True,
                )
                response.raise_for_status()
                require(
                    response.status_code == 200 and "text/html" in response.headers["content-type"],
                    "SEC content type",
                )
                directory = LIVE / doc["accession"]
                directory.mkdir(parents=True, exist_ok=True)
                (directory / path.rsplit("/", 1)[1]).write_bytes(response.content)


if __name__ == "__main__":
    fetch()
