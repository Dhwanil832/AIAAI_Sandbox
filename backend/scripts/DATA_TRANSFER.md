# Copying this app's data to another machine

Git carries only the code. The data lives in three services, so it is moved with two scripts:

| Data | Where it lives | Moved as |
|---|---|---|
| Accounts (with password hashes), reports, historical records, baseline/sandbox flags, migrations | PostgreSQL `safety_chatbot_db` | `safety_chatbot_db.dump` |
| Similar-incident vectors | Qdrant collection `incident_reports` | `qdrant_points.jsonl.gz` (plain JSON; Qdrant snapshots fail to restore on Windows) |
| Vision photos | MinIO bucket `safety-chatbot` | `minio/` folder |

## 1. Export (on the source machine)

Run in the conda env that runs the backend, with Postgres, Qdrant and MinIO running:

    python backend/scripts/export_data.py --backend-dir "<repo>\backend" --out "<somewhere>\safety-chatbot-data-export"

This is read-only. It writes the files above plus `MANIFEST.json` (row counts, versions, sha256 checksums).
**The bundle contains password hashes: copy it over a trusted channel, never commit it** (`*.dump` is git-ignored).

## 2. Import (on the target machine)

1. `git pull`, keeping the target's own `backend\.env`.
2. `pip install -r backend\requirements.txt`, then `npm install` in `frontend`.
3. Start Postgres, Qdrant (from its own folder, not from inside the repo), MinIO and Ollama.
4. Stop the backend and frontend if they are running.
5. Copy the bundle folder over and run **one command** (it asks nothing):

       python backend/scripts/import_data.py --backend-dir "<repo>\backend" --bundle "<path>\safety-chatbot-data-export"

   It verifies the bundle, backs up the target's current database (`pre_import_backup_*.dump` in the bundle folder),
   **replaces** Postgres, Qdrant and MinIO, verifies counts against the manifest, and if everything matches starts the
   backend (`:8000`) and frontend (`:5173`). Any mismatch or error stops it before the app is started.

Options: `--pg-bin "C:\Program Files\PostgreSQL\16\bin"` if `pg_restore` is not found, `--confirm` to be asked first,
`--no-start` to skip launching the app. The target PostgreSQL must be the same major version as the source or newer.

The target uses its **own** `backend\.env` (its own `SECRET_KEY`, database/Qdrant/MinIO addresses and keys), so everyone
signs in again after an import. Passwords are unchanged.
