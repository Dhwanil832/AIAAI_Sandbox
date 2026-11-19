"""
import_data.py  --  make THIS machine's Safety Chatbot data an exact copy of an export bundle.

!! DESTRUCTIVE: replaces the target Postgres database, the Qdrant collection and the MinIO bucket
!! with the contents of the bundle. Anything that exists only on this machine is lost.

Run on the target PC, in the conda env that runs the backend (needs psycopg2, minio, httpx -- all installed by
requirements.txt), with Postgres, Qdrant and MinIO RUNNING and the backend STOPPED:

  python import_data.py --backend-dir "C:\\path\\to\\safety-chatbot\\backend"
It does NOT ask for confirmation. It backs up the target's existing database first (pre_import_backup_*.dump next to
this script), replaces everything, verifies the result, and on success starts the backend and frontend.
Optional: --pg-bin "C:\\Program Files\\PostgreSQL\\16\\bin"   --confirm (ask first)   --no-start (don't launch the app)

It uses the TARGET's own backend\\.env for the database / Qdrant / MinIO addresses and credentials,
and checks every file against MANIFEST.json (sha256) before touching anything.
"""
import argparse, glob, gzip, hashlib, json, os, shutil, subprocess, sys
from urllib.parse import urlparse, unquote

HERE = os.path.dirname(os.path.abspath(__file__))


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
    f = shutil.which(name)
    if f:
        cands.append(f)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend-dir", required=True, help="the TARGET's backend folder (contains its own .env)")
    ap.add_argument("--bundle", default=None, help="folder made by export_data.py (default: this script's own folder when it contains MANIFEST.json)")
    ap.add_argument("--pg-bin")
    ap.add_argument("--yes", action="store_true", help="(no-op, kept for compatibility: it never asks by default)")
    ap.add_argument("--confirm", action="store_true", help="ask for the database name before replacing anything")
    ap.add_argument("--no-start", action="store_true", help="do not start the backend/frontend after a successful import")
    a = ap.parse_args()

    if a.bundle is None:
        if os.path.exists(os.path.join(HERE, "MANIFEST.json")):
            a.bundle = HERE
        else:
            sys.exit('ERROR: pass --bundle "<folder made by export_data.py>" (the folder containing MANIFEST.json).')
    manifest = json.load(open(os.path.join(a.bundle, "MANIFEST.json"), encoding="utf-8"))
    env = load_env(os.path.join(a.backend_dir, ".env"))
    u = urlparse(env["DATABASE_URL"])
    db = u.path.lstrip("/")
    q = env["QDRANT_URL"].rstrip("/")
    coll = env["QDRANT_COLLECTION"]
    bucket = env["MINIO_BUCKET"]
    src_bucket = manifest["minio"]["bucket"]

    # ---- 1. verify the bundle ----
    print("Verifying bundle checksums ...")
    for name, meta in manifest["files"].items():
        p = os.path.join(a.bundle, name)
        if not os.path.exists(p) or sha256(p) != meta["sha256"]:
            sys.exit(f"ERROR: {name} is missing or corrupted (checksum mismatch). Re-copy the bundle.")
    for o in manifest["minio"]["objects"]:
        p = os.path.join(a.bundle, "minio", src_bucket, *o["name"].split("/"))
        if not os.path.exists(p) or sha256(p) != o["sha256"]:
            sys.exit(f"ERROR: MinIO file {o['name']} is missing or corrupted.")
    print("  bundle OK (created", manifest["created_at"], "on", manifest["source_host"] + ")")

    # ---- 2. confirm ----
    print(f"\nThis will REPLACE on this machine:\n  - Postgres database '{db}' on {u.hostname}:{u.port or 5432}"
          f"\n  - Qdrant collection '{coll}' at {q}\n  - MinIO bucket '{bucket}' at {env['MINIO_ENDPOINT']}")
    if a.confirm and input(f"Type the database name ({db}) to continue: ").strip() != db:
        sys.exit("Cancelled. Nothing was changed.")
    print("Proceeding without a prompt (use --confirm to be asked first).")

    import httpx
    import psycopg2
    from psycopg2 import sql
    from minio import Minio

    # ---- 3. Postgres ----
    pg_env = dict(os.environ, PGPASSWORD=unquote(u.password or ""))
    base = ["-h", u.hostname or "localhost", "-p", str(u.port or 5432), "-U", unquote(u.username)]
    print(f"\n[1/3] Restoring Postgres '{db}' ...")
    admin = psycopg2.connect(dbname="postgres", user=unquote(u.username), password=unquote(u.password or ""),
                             host=u.hostname or "localhost", port=u.port or 5432)
    admin.autocommit = True
    cur = admin.cursor()
    # Automatic safety net: keep a copy of whatever this PC has now, so nothing is lost without a prompt.
    cur.execute("select 1 from pg_database where datname=%s", (db,))
    if cur.fetchone():
        import datetime
        bk = os.path.join(a.bundle, f"pre_import_backup_{db}_{datetime.datetime.now():%Y%m%d_%H%M%S}.dump")
        rb = subprocess.run([find_pg_tool("pg_dump", a.pg_bin), *base, "-Fc", "--no-owner", "-f", bk, db],
                            env=pg_env, capture_output=True, text=True)
        print(f"  existing database backed up -> {bk}" if rb.returncode == 0
              else f"  WARNING: could not back up the existing database ({rb.stderr.strip()[:200]}); continuing")
    cur.execute("select pg_terminate_backend(pid) from pg_stat_activity where datname=%s and pid<>pg_backend_pid()", (db,))
    cur.execute(sql.SQL("drop database if exists {}").format(sql.Identifier(db)))
    cur.execute(sql.SQL("create database {}").format(sql.Identifier(db)))
    admin.close()
    r = subprocess.run([find_pg_tool("pg_restore", a.pg_bin), *base, "-d", db, "--no-owner", "--no-privileges",
                        os.path.join(a.bundle, "safety_chatbot_db.dump")], env=pg_env, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-1500:])
        sys.exit("ERROR: pg_restore failed. (The target PostgreSQL must be the same major version as the source or newer.)")

    # ---- 4. Qdrant ----
    print(f"[2/3] Restoring Qdrant '{coll}' ...")
    httpx.delete(f"{q}/collections/{coll}", params={"wait": "true"}, timeout=120)
    with gzip.open(os.path.join(a.bundle, "qdrant_points.jsonl.gz"), "rt", encoding="utf-8") as f:
        header = json.loads(f.readline())
        r = httpx.put(f"{q}/collections/{coll}", params={"wait": "true"}, timeout=120,
                      json={"vectors": header["vectors"], "on_disk_payload": header.get("on_disk_payload", True)})
        if r.status_code >= 300:
            sys.exit(f"ERROR: could not create Qdrant collection: {r.status_code} {r.text[:300]}")
        for field, spec in (header.get("payload_schema") or {}).items():
            httpx.put(f"{q}/collections/{coll}/index", params={"wait": "true"}, timeout=120,
                      json={"field_name": field, "field_schema": spec.get("data_type", "keyword")})
        batch = []

        def flush():
            if not batch:
                return
            rr = httpx.put(f"{q}/collections/{coll}/points", params={"wait": "true"}, json={"points": batch}, timeout=600)
            if rr.status_code >= 300:
                sys.exit(f"ERROR: Qdrant upsert failed: {rr.status_code} {rr.text[:300]}")
            batch.clear()

        for line in f:
            batch.append(json.loads(line))
            if len(batch) >= 64:
                flush()
        flush()

    # ---- 5. MinIO ----
    print(f"[3/3] Restoring MinIO bucket '{bucket}' ...")
    mc = Minio(env["MINIO_ENDPOINT"], access_key=env["MINIO_ACCESS_KEY"], secret_key=env["MINIO_SECRET_KEY"], secure=False)
    if not mc.bucket_exists(bucket):
        mc.make_bucket(bucket)
    for o in list(mc.list_objects(bucket, recursive=True)):
        mc.remove_object(bucket, o.object_name)
    for o in manifest["minio"]["objects"]:
        mc.fput_object(bucket, o["name"], os.path.join(a.bundle, "minio", src_bucket, *o["name"].split("/")))

    # ---- 6. verify ----
    print("\nVerifying ...")
    ok = True
    conn = psycopg2.connect(env["DATABASE_URL"])
    c = conn.cursor()
    for t, n in manifest["table_counts"].items():
        c.execute(f'select count(*) from "{t}"')
        got = c.fetchone()[0]
        if got != n:
            ok = False
            print(f"  MISMATCH table {t}: expected {n}, got {got}")
    c.execute("select version_num from alembic_version")
    av = c.fetchone()[0]
    if av != manifest["alembic_version"]:
        ok = False
        print(f"  MISMATCH alembic version {av} != {manifest['alembic_version']}")
    conn.close()
    pts = httpx.get(f"{q}/collections/{coll}", timeout=60).json()["result"]["points_count"]
    if pts != manifest["qdrant"]["points_count"]:
        ok = False
        print(f"  MISMATCH qdrant points: expected {manifest['qdrant']['points_count']}, got {pts}")
    nobj = sum(1 for _ in mc.list_objects(bucket, recursive=True))
    if nobj != manifest["minio"]["object_count"]:
        ok = False
        print(f"  MISMATCH minio objects: expected {manifest['minio']['object_count']}, got {nobj}")

    if not ok:
        sys.exit("\nFinished with MISMATCHES above -- do not use this copy until they are explained. (Apps not started.)")

    print("\nSUCCESS: this machine now matches the export.")
    if a.no_start:
        print("Next: start the backend and frontend, then sign in as 'Code'.")
        return

    # ---- 7. next step: start the app ----
    print("Starting the backend and frontend in their own windows ...")
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    frontend = os.path.normpath(os.path.join(a.backend_dir, "..", "frontend"))
    subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", "8000"], cwd=a.backend_dir, creationflags=flags)
    npm = shutil.which("npm")
    if os.path.isdir(frontend) and npm:
        subprocess.Popen([npm, "run", "dev"], cwd=frontend, creationflags=flags)
    elif os.path.isdir(frontend):
        print("  npm not found on PATH - start the frontend yourself: cd frontend && npm run dev")
    print("Backend:  http://localhost:8000   Frontend: http://localhost:5173   (sign in as 'Code')")


if __name__ == "__main__":
    main()
