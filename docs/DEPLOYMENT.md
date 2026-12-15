# Local container deployment

Prerequisites: Docker Desktop with Linux containers, Compose v2, and a working local `.env` with the selected provider credentials. Never commit `.env`. Review the two sample JSON files for personal data before building or committing. The image uses Python 3.14 to match the validated Windows interpreter; dependencies retain existing version constraints (not a reproducible lock).

```powershell
docker compose version
docker compose build
docker compose up -d
docker compose ps
Invoke-RestMethod http://127.0.0.1:8000/health/ready
```

The container starts with fresh SQLite databases in a named volume, not the host's existing database. Sample JSON files are copied into the volume on first use. Provision a known sample employee interactively:

```powershell
docker compose exec api python -m scripts.provision_identity EMP1024 admin
```

Open http://127.0.0.1:8501 and sign in. Verify knowledge search, ticket lookup/creation and logout. Use separate sample identities to validate roles. API and UI are published only on host loopback; do not expose them publicly. API has one worker because rate limiting and other coordination are process-local. No provider credentials are passed to the UI container.

For optional hybrid retrieval set `INSTALL_HYBRID=true` and `ITASSIST_HYBRID_RAG=true` in `.env`, rebuild and restart; this may require substantial model downloads and compatible wheels. Default deployment uses keyword retrieval. To switch providers update `LLM_PROVIDER` and credentials in `.env` and run `docker compose up -d --force-recreate api`.

```powershell
docker build --target test -t itassist-test .
docker run --rm itassist-test
docker compose logs --tail 50 api
docker compose down
```

Do not use `down -v` unless intentionally deleting all container data. Named volumes persist across normal shutdown. GitHub Actions builds the test image, runs regression and builds the release image; it does not publish or deploy to a cloud service. Docker build, Linux regression, and live provider smoke tests require execution in the target environment. No claim of production certification is made.
