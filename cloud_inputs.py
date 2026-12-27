"""Provision missing server-only inputs from the verified official archive."""
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile
from hashlib import sha256
from urllib.request import urlopen
import os
import duckdb

URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
DIGEST = "51695f151f550dbf3268389acac242c2fae7973002977125c353b34df342946e"

def build(data):
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Competition archive differs from the verified v1.1 copy.")
    directory = Path("dataset")
    directory.mkdir(exist_ok=True)
    with ZipFile(BytesIO(data)) as archive:
        for name in ("orders.csv", "experiment_assignment.csv", "cost_sheet.json",
                     "cost_rider_by_hour.csv", "stores.csv"):
            dest = directory / name
            payload = archive.read(name)
            if dest.exists() and dest.read_bytes() != payload:
                raise ValueError("Existing input differs: " + name)
            dest.write_bytes(payload)
    with duckdb.connect(config={"threads": 2, "memory_limit": "450MB"}) as db:
        for name in ("analysis.sql", "stage2_analysis.sql"):
            sql = Path(name).read_text(encoding="utf8")
            if name == "analysis.sql":
                sql = sql.replace("CREATE OR REPLACE VIEW normalized_orders", "CREATE OR REPLACE TABLE normalized_orders")
            db.execute(sql.replace("TO 'margin_orders.parquet'", "TO 'margin_build.parquet'"))
        if db.execute("SELECT count(*),sum(is_night::INT) FROM 'margin_build.parquet'").fetchone() != (173726,29343):
            raise ValueError("Unexpected dashboard population")
    os.replace("margin_build.parquet", "margin_orders.parquet")

def ensure_inputs():
    if Path("margin_orders.parquet").exists():
        return
    if os.getenv("ZIPPTO_LOAD_DATA") != "1":
        raise RuntimeError("Run the local pipeline or enable ZIPPTO_LOAD_DATA in Streamlit secrets.")
    with urlopen(URL, timeout=60) as response:
        build(response.read(12_000_000))
