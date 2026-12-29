# Anfinity search verification

The offline runs exercise application code and test substitutes. The live driver uses an actual local deployment. Keep their reports separate.

## Focused checks

Run these from the repository root, in separate processes. The Python checks inject their own dependencies into the process. They do not start Anfinity or import application settings. The FastAPI tests mount the real routers and use ASGI transport with fake SQL, Redis, authentication, provider and vector dependencies.

```sh
python -B Server/benchmarks/check_search.py
python -B Server/benchmarks/check_routes.py
python -B Server/benchmarks/check_driver.py
# The API client checks use TypeScript from the frontend development dependencies.
node --test frontend/tools/progressive-search.test.mjs frontend/tools/search-client.test.mjs
python -B Server/benchmarks/local_retrieval.py > local-retrieval.jsonl
```

The review environment used Linux x86-64, an AMD EPYC 9V74 shared host, Python 3.12.16, httpx 0.28.1, FastAPI 0.141.1, Pydantic 2.13.4 and Node 24.24.0 with native TypeScript stripping. The service pins some different versions. Run the repository suite with its own dependencies before release.

## Offline observations

Each cell ran 40 requests after two warm-ups per corpus, alternating the two ranking policies. The input uses seed 29122026 and a deterministic 128-dimensional token projection. The real fallback vector store scans all points in Python. The timer covers dispatch to a thread, token projection, the scan and ranking. No SQL, Qdrant server, HTTP, queue, embedding model or language model ran in this experiment.

| Documents | Concurrency | p50 ms | p95 ms | Target in first 10 | Empty responses |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 | 1 | 6.05 | 8.82 | 22/40 | 5 |
| 100 | 5 | 31.59 | 60.26 | 22/40 | 5 |
| 100 | 20 | 96.14 | 226.40 | 22/40 | 5 |
| 1,000 | 1 | 33.30 | 43.37 | 17/40 | 0 |
| 1,000 | 5 | 168.83 | 291.24 | 17/40 | 0 |
| 1,000 | 20 | 579.37 | 914.66 | 17/40 | 0 |
| 10,000 | 1 | 339.72 | 443.83 | 6/40 | 0 |
| 10,000 | 5 | 1707.87 | 2132.46 | 6/40 | 0 |
| 10,000 | 20 | 5129.93 | 8844.85 | 6/40 | 0 |

Raw samples are in [offline-samples.csv](offline-samples.csv). At 10,000 documents the fallback took about 14 seconds for 40 calls even as concurrency increased. It cannot establish Qdrant capacity. The target counts describe a small deterministic projection with similar templates, not model recall. A repeated first-point upsert left collection sizes unchanged. That checks fallback replacement only, not worker recovery.

## Live deployment protocol

Use an isolated test instance at 127.0.0.1:8080. Live mode writes synthetic documents and usage records. Pair mode also invokes the configured model. Keep model calls local and ensure the account has sufficient quota. Never check in tokens, signed URLs or deployment logs.

1. Record the service SHA, hardware, container digests, resolved dependencies, model digests, vector dimensions, queue depth, rate limits, quotas and worker counts. Use the same embedding settings for API and workers. Fix a baseline such as local Ollama nomic-embed-text at 768 dimensions, one API process and four Celery workers. Check the actual model and turn off provider fallback for comparable runs.
2. Use disposable TLS-enabled PostgreSQL, Redis, Qdrant and a private S3-compatible test bucket. Verify the bucket in the API and worker settings exists. The Compose helper names a different bucket. From Server run migrations with `python -m alembic upgrade head`, verify the current revision and start `python -m celery -A app.celery_app:celery_app worker --concurrency=4 --loglevel=info` and `python -m uvicorn app.main:app --host 127.0.0.1 --port 8080` in separate processes.
3. Before timing, upload a known file in a smoke workspace and verify its indexed state, Qdrant points and expected search result. Verify another test workspace cannot retrieve it. Interrupt a disposable worker mid-ingestion, restart it, reconcile SQL chunk IDs with vector IDs and check for duplicates and stranded jobs. Record retry events by task and document ID. A successful health response alone does not establish readiness.
4. Use a fresh empty workspace without notes for each cell. Obtain a local test token and workspace ID through the normal login and workspace creation flows. From the repository root run the following in Bash. Output directories must be new.

```bash
python -B Server/benchmarks/workspace_load.py /tmp/fixture-only --size 100
read -rsp 'Local test token ' ANFINITY_TEST_TOKEN
export ANFINITY_TEST_TOKEN
read -rp 'Fresh workspace UUID ' WS
python -B Server/benchmarks/workspace_load.py /tmp/n100-c1-r1 \
  --size 100 --concurrency 1 --workspace "$WS" --live-local --paired
unset ANFINITY_TEST_TOKEN
```

Repeat each combination of 100, 1,000 and 10,000 documents with 1, 5 and 20 concurrent clients three times, rotating order. Report per-run values and median and range across repetitions. Use a fresh output directory per run. A new workspace gives new response cache keys without cold-starting every service.

- Count indexed documents from the first submission until the final status poll. Two-second polling plus pagination can overstate completion time. Reject incomplete corpora. The driver never retries. Count worker retries separately from Celery events, reporting unavailable telemetry as unknown.
- Score 100 unique queries at limit 10. Each query has one relevant document, so document recall@10 equals the hit rate. Empty responses count as misses. Report hits per attempt and per valid response alongside failures. Evaluate paraphrases and unanswerable questions separately before generalizing beyond identifier lookup.
- Repeat the same queries ten times for cache measurements. Separate observed cache hits and misses. Report nearest-rank p50/p95/p99 at the client and retain the sample sizes. Small samples make p99 exploratory.
- The optional final 100 pairs issue GET /search/semantic and POST /query concurrently. This doubles the maximum number of outstanding HTTP requests. Both timers start at the same instant and end when the first or last response has been read and decoded. A degraded search counts as an error. The without_evidence count covers valid pairs with zero confidence, no sources or the standard insufficient-evidence message. Those responses cannot contribute to the source-and-minutes count. Check the source-and-minutes proxy against generation status and actual answer text. Match audit records by answer ID. Count abstentions, fallbacks, failed generations and provider time separately. An HTTP success can carry an abstention.
- In a browser, delay each request in turn and verify the first successful section renders while the other remains pending. Repeat with one rejection, a quick replacement query and a workspace switch. Confirm stale content never reappears. Record first visible results separately from HTTP timing.

Reject reports from mixed deployments, mock storage, partial corpora or unexpected model changes. Keep sanitized run.json, fixture.json, ids.json, events.jsonl, ingestion.json, search.json and paired.json with the service metadata. The recorded driver checkout alone does not identify the service.
