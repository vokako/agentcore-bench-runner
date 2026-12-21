#!/usr/bin/env python3
"""Check that a secret string appears in none of the S3 artifacts of the given runs.
Prints only counts and the S3 keys that contain it, never the secret.

    .venv/bin/python scripts/scan_secret_leak.py <secret-file> runs/<run> [...]
"""
import io, json, sys, tarfile
from concurrent.futures import ThreadPoolExecutor
import boto3

secret = open(sys.argv[1]).read().strip().encode()
s3 = boto3.client("s3", region_name="us-east-2")


def scan(uri):
    b, p = uri[5:].split("/", 1)
    hits, n = [], 0
    for o in s3.list_objects_v2(Bucket=b, Prefix=p).get("Contents", []):
        body = s3.get_object(Bucket=b, Key=o["Key"])["Body"].read(); n += 1
        blobs = [body]
        if o["Key"].endswith(".tgz"):
            try:
                t = tarfile.open(fileobj=io.BytesIO(body))
                blobs += [t.extractfile(m).read() for m in t.getmembers() if m.isfile()]
            except Exception:  # noqa: BLE001
                pass
        if any(secret in x for x in blobs):
            hits.append(o["Key"])
    return n, hits


uris = []
for run in sys.argv[2:]:
    uris += [json.loads(l)["results"] for l in open(f"{run}/results.jsonl") if json.loads(l).get("results")]
with ThreadPoolExecutor(16) as ex:
    res = list(ex.map(scan, uris))
print(f"trials {len(uris)}, objects {sum(n for n, _ in res)}, objects containing the secret: {sum(len(h) for _, h in res)}")
for _, h in res:
    for k in h:
        print("HIT", k)
