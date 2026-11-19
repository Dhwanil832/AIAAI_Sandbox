"""
export_data.py  --  snapshot this machine's Safety Chatbot data into one portable folder.

Captures (read-only on the source):
  * Postgres database  -> safety_chatbot_db.dump      (pg_dump custom format: users + password hashes,
                                                       baseline/sandbox flags, reports, historical data, alembic version)
  * Qdrant collection  -> qdrant_points.jsonl.gz      (collection settings + every point's id, vector and payload)
  * MinIO bucket       -> minio/<bucket>/...           (vision photos)
  * MANIFEST.json      -> row counts, versions and sha256 checksums, verified again by import_data.py

Usage (conda env "safety-chatbot"):
  python export_data.py --backend-dir "C:\\path\\to\\safety-chatbot\\backend" --out "C:\\Users\\you\\Desktop\\safety-chatbot-data-export"
"""
import argparse, datetime, glob, gzip, hashlib, json, os, platform, shutil, subprocess, sys, urllib.request
from urllib.parse import urlparse, unquote


def load_env(path):
    env = {}
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def find_pg_tool(name, hint=None):
    cands = []
    if hint:
        cands.append(os.path.join(hint, name + (".exe" if os.name == "nt" else "")))
    found = shutil.which(name)
    if found:
        cands.append(found)
    cands += sorted(glob.glob(r"C:\Program Files\PostgreSQL\*\bin\%s.exe" % name), reverse=True)
    for c in cands:
        if c and os.path.exists(c):
            return c
    sys.exit(f"ERROR: could not find {name}. Pass --pg-bin <PostgreSQL bin folder>.")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def http(method, url, **kw):
    req = urllib.request.Request(url, method=method, **kw)
    return urllib.request.urlopen(req, timeout=300)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pg-bin")
    a = ap.parse_args()

    env = load_env(os.path.join(a.backend_dir, ".env"))
    out = a.out
    os.makedirs(out, exist_ok=True)
    manifest = {"created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "source_host": platform.node(), "files": {}}

    # ---------- Postgres ----------
    u = urlparse(env["DATABASE_URL"])
    db = u.path.lstrip("/")
    pg_env = dict(os.environ, PGPASSWORD=unquote(u.password or ""))
    dump = os.path.join(out, "safety_chatbot_db.dump")
    print(f"[1/3] pg_dump {db} ...")
    subprocess.run([find_pg_tool("pg_dump", a.pg_bin), "-h", u.hostname or "localhost", "-p", str(u.port or 5432),
                    "-U", unquote(u.username), "-Fc", "--no-owner", "--no-privileges", "-f", dump, db],
                   env=pg_env, check=True)
    import psycopg2
    conn = psycopg2.connect(env["DATABASE_URL"])
    cur = conn.cursor()
    cur.execute("show server_version")
    manifest["postgres_version"] = cur.fetchone()[0]
    cur.execute("select version_num from alembic_version")
    manifest["alembic_version"] = cur.fetchone()[0]
    cur.execute("select table_name from information_schema.tables where table_schema='public' order by 1")
    counts = {}
    for (t,) in cur.fetchall():
        cur.execute(f'select count(*) from "{t}"')
        counts[t] = cur.fetchone()[0]
    manifest["database"] = db
    manifest["table_counts"] = counts
    cur.execute("select count(*) from incident_reports where sandbox_id is not null")
    manifest["sandbox_report_rows"] = cur.fetchone()[0]
    conn.close()
    manifest["files"]["safety_chatbot_db.dump"] = {"sha256": sha256(dump), "bytes": os.path.getsize(dump)}

    # ---------- Qdrant ----------
    # Exported as plain JSON (collection settings + every point's id, vector and payload) and rebuilt through
    # Qdrant's normal API. Qdrant's own snapshot restore is fragile across OS/versions (it fails on Windows).
    q = env["QDRANT_URL"].rstrip("/")
    coll = env["QDRANT_COLLECTION"]
    print(f"[2/3] Qdrant collection '{coll}' (points as JSON) ...")
    info = json.load(http("GET", f"{q}/collections/{coll}"))["result"]
    params = info["config"]["params"]
    qpath = os.path.join(out, "qdrant_points.jsonl.gz")
    n, offset = 0, None
    with gzip.open(qpath, "wt", encoding="utf-8") as f:
        header = {"collection": coll, "vectors": params["vectors"],
                  "on_disk_payload": params.get("on_disk_payload", True),
                  "payload_schema": info.get("payload_schema", {})}
        f.write(json.dumps(header) + "\n")
        while True:
            body = {"limit": 256, "with_payload": True, "with_vector": True}
            if offset is not None:
                body["offset"] = offset
            res = json.load(http("POST", f"{q}/collections/{coll}/points/scroll", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}))["result"]
            for p in res["points"]:
                f.write(json.dumps({"id": p["id"], "vector": p["vector"], "payload": p["payload"]}) + "\n")
                n += 1
            offset = res.get("next_page_offset")
            if offset is None:
                break
    manifest["qdrant"] = {"collection": coll, "points_count": n, "vectors": params["vectors"]}
    manifest["files"]["qdrant_points.jsonl.gz"] = {"sha256": sha256(qpath), "bytes": os.path.getsize(qpath)}

    # ---------- MinIO ----------
    from minio import Minio
    bucket = env["MINIO_BUCKET"]
    print(f"[3/3] MinIO bucket '{bucket}' ...")
    mc = Minio(env["MINIO_ENDPOINT"], access_key=env["MINIO_ACCESS_KEY"], secret_key=env["MINIO_SECRET_KEY"], secure=False)
    objs = []
    if mc.bucket_exists(bucket):
        for o in mc.list_objects(bucket, recursive=True):
            dest = os.path.join(out, "minio", bucket, *o.object_name.split("/"))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            mc.fget_object(bucket, o.object_name, dest)
            objs.append({"name": o.object_name, "bytes": o.size, "sha256": sha256(dest)})
    manifest["minio"] = {"bucket": bucket, "object_count": len(objs), "objects": objs}

    json.dump(manifest, open(os.path.join(out, "MANIFEST.json"), "w", encoding="utf-8"), indent=2)
    print("\nExport complete ->", out)
    print("Postgres tables:", {k: v for k, v in counts.items() if v})
    print("Qdrant points:", n, "| MinIO objects:", len(objs))


if __name__ == "__main__":
    main()
