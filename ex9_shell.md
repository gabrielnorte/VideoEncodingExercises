# Exercise 9 — Before/after verification of accepted infrastructure changes

This guide is tailored to the accepted/rejected decisions for `practice_1.zip`. Run it **twice** from the project root (the directory containing `Dockerfile` and `docker-compose.yml`):

1. **BEFORE:** run the baseline commands before editing anything.
2. **AFTER:** apply only the accepted changes, then repeat the same checks.

The commands record Docker image sizes, build-context sizes, layer-cache behaviour, user IDs and permissions, read-only filesystem settings, capabilities, resource limits, healthchecks, shutdown time, log rotation, ignored/tracked files and secret hygiene. The guide measures results; it does not apply the proposed changes automatically.

## Decisions covered

| Review point | Decision | What this guide verifies |
|---|---|---|
| API runs as root | Accept | API UID/GID and runtime security settings |
| No CPU, memory or PID limits | Accept | Compose configuration, live usage, OOM/restart status |
| `.dockerignore` misses nested caches / context too large | Accept | Build context transfer size and cache-file exclusion |
| Floating base tags / unpinned Python requirements | Reject | No pinning or lock-file changes are expected |
| FFmpeg server shutdown / SIGTERM | Accept | Stop duration and exit status with `init: true` |
| API and image healthchecks | Accept | Image- and Compose-level health status |
| Writable root FS / capabilities / privilege escalation | Accept | Read-only root, tmpfs, dropped caps, no-new-privileges |
| Bind API to loopback / FFmpeg unauthenticated | Reject | Existing port bindings should remain unchanged |
| Container logs do not rotate | Accept | Docker logging driver and rotation options |
| Image/vulnerability scanning and rebuild policy | Reject | No Trivy/Grype/Scout or rebuild-policy changes required |
| Replace Debian FFmpeg package with minimal/static FFmpeg | Reject | Keep the current full Debian FFmpeg package |
| `ffmpeg_ex2` root user / command correction | Reject | Leave this exercise unchanged |
| Cleanup, `.gitignore`, tracked outputs, labels, `pull_policy` | Accept | Git hygiene, labels and Compose pull policy |

> **Scope note:** The accepted image-size reduction in this decision set comes mainly from excluding unnecessary files from the **build context** and not copying nested Python caches. The separate proposal to remove FFmpeg from the API image or replace the FFmpeg image with a minimal/static build was **not accepted**, so do not expect those image-size reductions.

## 0. Prepare a before/after evidence directory

Run once before changes:

```bash
mkdir -p outputs/ex9
printf 'BEFORE snapshot: %s\n' "$(date -Is)" | tee outputs/ex9/BEFORE.txt
```

Run after changes with a distinct file:

```bash
printf 'AFTER snapshot: %s\n' "$(date -Is)" | tee outputs/ex9/AFTER.txt
```

Record tool versions and working-tree state in each snapshot (change `before` to `after` on the second run):

```bash
{
  date -Is
  docker version
  docker compose version
  git status --short
  git diff -- Dockerfile ffmpeg_ex5/Dockerfile docker-compose.yml .dockerignore .gitignore ffmpeg_ex5/server.py
} > outputs/ex9/environment-before.txt 2>&1
```

Do not overwrite the `before` reports when performing the after checks.

## 1. Docker image sizes and layer history

Build the project images. On the first run this establishes the baseline; repeat after the accepted changes:

```bash
docker compose build --progress=plain 2>&1 | tee outputs/ex9/build-before.txt
```

Capture the image sizes and IDs:

```bash
{
  date -Is
  docker image ls --format 'table {{.Repository}}\t{{.Tag}}\t{{.ID}}\t{{.Size}}' \
    | grep -E 'REPOSITORY|practice1-(api|ffmpeg-service|test)'
} | tee outputs/ex9/image-sizes-before.txt
```

Capture the full image metadata size in bytes (Docker's `Size` is the image's virtual size):

```bash
for image in practice1-api practice1-ffmpeg-service practice1-test; do
  if docker image inspect "$image" >/dev/null 2>&1; then
    docker image inspect "$image" --format '{{.RepoTags}} ID={{.Id}} Size={{.Size}} bytes'
  fi
done | tee outputs/ex9/image-inspect-sizes-before.txt
```

Inspect layer history to identify large install/copy layers:

```bash
docker history --no-trunc practice1-api | tee outputs/ex9/history-api-before.txt
docker history --no-trunc practice1-ffmpeg-service | tee outputs/ex9/history-ffmpeg-before.txt
```

Compare the `before` and `after` image size reports. A smaller build context does not guarantee a smaller final image by the same amount; `.dockerignore` reduces data sent to the builder, while only files copied into image layers affect the resulting image.

## 2. Build-context size and `.dockerignore`

BuildKit prints the actual transferred context. Capture the API and FFmpeg build output separately:

```bash
docker compose build --no-cache --progress=plain api 2>&1 | tee outputs/ex9/context-api-before.txt
docker compose build --no-cache --progress=plain ffmpeg 2>&1 | tee outputs/ex9/context-ffmpeg-before.txt
```

Extract the reported context transfer lines:

```bash
grep -iE 'transferring context|load build context' outputs/ex9/context-*-before.txt
```

Also record a local inventory (this is **not** the exact Docker build-context size):

```bash
du -sh . .git outputs media 2>/dev/null | tee outputs/ex9/disk-usage-before.txt
find . -type d -name __pycache__ -print
find . -type f \( -name '*.pyc' -o -name '.pytest_cache' \) -print
```

Check that the whitelist includes all paths needed by the Dockerfile `COPY` instructions:

```bash
grep -nE '^(COPY|ADD|FROM)' Dockerfile ffmpeg_ex5/Dockerfile
```

After the `.dockerignore` update, rebuild both the API and test targets. A successful build confirms that the allowlist did not exclude a required source directory:

```bash
docker compose build --no-cache --progress=plain api test
```

Expected after: the root-context transfer should be substantially smaller; nested `__pycache__`, `*.pyc`, `.pytest_cache`, `.git`, generated outputs and media should not be sent in the API context unless explicitly allowed.

## 3. Layer caching behaviour

Run two consecutive builds without changing source files. The second build should reuse cached layers:

```bash
docker compose build --progress=plain api 2>&1 | tee outputs/ex9/cache-api-first-before.txt
docker compose build --progress=plain api 2>&1 | tee outputs/ex9/cache-api-second-before.txt
```

Check for cache hits:

```bash
grep -i 'cached' outputs/ex9/cache-api-second-before.txt || true
```

The dependency layer should be cached if `requirements.txt` has not changed. The Dockerfile should preserve this order:

```dockerfile
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY services ./services
```

After the accepted changes, repeat into `*-after.txt` files. The `.dockerignore` cleanup should avoid cache files changing the build context and invalidating copy layers. Do not use `--no-cache` for this cache experiment; use it only for context-size/build-validity checks.

Optional: show Docker's build cache usage:

```bash
docker buildx du
```

## 4. Runtime user, filesystem permissions and container hardening

Start the services (see §7) before running these commands. Inspect process identity and Linux security fields:

```bash
for service in api ffmpeg; do
  echo "--- $service"
  docker compose exec -T "$service" id
  docker compose exec -T "$service" sh -c 'grep -E "^(Uid|Gid|CapEff|NoNewPrivs):" /proc/1/status'
done
```

Expected after: API runs as UID/GID `10001`; FFmpeg continues to run as an unprivileged account (the recommended Dockerfile change gives it UID/GID `10001`). `NoNewPrivs` should be `1`; with all capabilities dropped, `CapEff` should be all zeroes.

Inspect the Docker runtime configuration:

```bash
for service in api ffmpeg; do
  cid="$(docker compose ps -q "$service")"
  echo "--- $service ($cid)"
  docker inspect "$cid" --format 'User={{.Config.User}} ReadonlyRootfs={{.HostConfig.ReadonlyRootfs}} CapDrop={{json .HostConfig.CapDrop}} SecurityOpt={{json .HostConfig.SecurityOpt}} Tmpfs={{json .HostConfig.Tmpfs}}'
done | tee outputs/ex9/security-settings-before.txt
```

Check whether `/tmp` is writable while the root filesystem is read-only:

```bash
for service in api ffmpeg; do
  echo "--- $service /tmp write test"
  docker compose exec -T "$service" sh -c 'f=$(mktemp /tmp/ex9-check.XXXXXX) && echo ok > "$f" && cat "$f" && rm "$f"'
done
```

The test should succeed because `/tmp` is mounted as tmpfs. Do not attempt to write to `/`, `/code`, or `/app`; those locations should remain read-only to the service users.

Check API matplotlib configuration (if matplotlib remains in requirements):

```bash
docker compose exec -T api sh -c 'echo "MPLCONFIGDIR=$MPLCONFIGDIR"; test "$MPLCONFIGDIR" = /tmp/matplotlib'
```

## 5. Healthchecks

Inspect Compose health state:

```bash
docker compose ps
for service in api ffmpeg; do
  cid="$(docker compose ps -q "$service")"
  docker inspect "$cid" --format "$service: status={{.State.Status}} health={{if .State.Health}}{{.State.Health.Status}}{{else}}not-configured{{end}}"
done | tee outputs/ex9/health-before.txt
```

Inspect healthchecks baked into the images:

```bash
docker image inspect practice1-api --format 'API image healthcheck={{json .Config.Healthcheck}}'
docker image inspect practice1-ffmpeg-service --format 'FFmpeg image healthcheck={{json .Config.Healthcheck}}'
```

Expected after: both Compose containers report `healthy`; both image configurations have a `HEALTHCHECK`. The API healthcheck should call `http://127.0.0.1:8000/health`; the FFmpeg image healthcheck should call `http://127.0.0.1:8080/health` using `python3`.

## 6. Resource limits and runtime consumption

Inspect the configured memory, CPU and PID limits:

```bash
for service in api ffmpeg; do
  cid="$(docker compose ps -q "$service")"
  echo "--- $service"
  docker inspect "$cid" --format 'MemoryBytes={{.HostConfig.Memory}} NanoCPUs={{.HostConfig.NanoCpus}} PidsLimit={{.HostConfig.PidsLimit}} Tmpfs={{json .HostConfig.Tmpfs}}'
done | tee outputs/ex9/resource-limits-before.txt
```

The proposed initial values are:

| Service | Memory | CPU | PID limit | `/tmp` |
|---|---:|---:|---:|---|
| API | 512 MiB | 1 | 128 | tmpfs |
| FFmpeg | 1 GiB | 2 | 256 | tmpfs, 256 MiB |

Watch live consumption in another terminal:

```bash
docker stats
```

Run a representative battle request (this is CPU/memory intensive; do not launch many in parallel on a lab machine):

```bash
time curl --fail --silent --show-error \
  -F 'file=@media/square.png' -F 'target_size_bytes=4096' -F 'wavelet=db2' \
  http://127.0.0.1:8000/dwt/jpeg-battle -o /tmp/ex9-battle.json
```

Check whether either container was OOM-killed or restarted:

```bash
for service in api ffmpeg; do
  cid="$(docker compose ps -q "$service")"
  docker inspect "$cid" --format "$service: status={{.State.Status}} OOMKilled={{.State.OOMKilled}} RestartCount={{.RestartCount}} ExitCode={{.State.ExitCode}}"
done | tee outputs/ex9/resource-state-before.txt
```

After limits are accepted, compare the measured peak usage and response time. The proposed limits are starting values; if the request fails due to memory/CPU constraints, tune them based on `docker stats` rather than removing limits without measurement.

## 7. Start services and run regression tests

Validate Compose and build the images:

```bash
docker compose config -q
docker compose build --progress=plain
```

Start the application and wait for healthchecks:

```bash
docker compose up -d --wait
docker compose ps
```

Check the health endpoints and API-to-FFmpeg communication:

```bash
curl --fail --silent --show-error http://127.0.0.1:8000/health
curl --fail --silent --show-error http://127.0.0.1:8080/health
curl --fail --silent --show-error http://127.0.0.1:8000/ffmpeg/version

docker compose exec -T api python -c \
  'import urllib.request; print(urllib.request.urlopen("http://ffmpeg:8080/health", timeout=3).read().decode())'
```

Run the test target:

```bash
docker compose --profile test run --build --rm test
```

Run representative API endpoint checks (project archive includes `media/square.png`):

```bash
# RGB -> YUV
curl --fail --silent --show-error -H 'Content-Type: application/json' \
  -d '{"r":255,"g":0,"b":0}' http://127.0.0.1:8000/color/rgb-to-yuv

# Resize image
curl --fail --silent --show-error -F 'file=@media/square.png' \
  -F 'width=128' -F 'height=128' \
  http://127.0.0.1:8000/image/resize -o /tmp/ex9-resized.png
file /tmp/ex9-resized.png

# Chroma subsampling
curl --fail --silent --show-error -F 'file=@media/square.png' \
  -F 'subsampling=4:2:0' http://127.0.0.1:8000/image/chroma -o /tmp/ex9-chroma.png
file /tmp/ex9-chroma.png

# Mini-JPEG
curl --fail --silent --show-error -F 'file=@media/square.png' -F 'quality=50' \
  http://127.0.0.1:8000/jpeg/encode

# DWT / codec battle (heavier)
curl --fail --silent --show-error -F 'file=@media/square.png' \
  -F 'target_size_bytes=4096' -F 'wavelet=db2' \
  http://127.0.0.1:8000/dwt/jpeg-battle -o /tmp/ex9-dwt-battle.json
```

Check that image processing was delegated to the remote FFmpeg container:

```bash
curl --silent --show-error -D - -o /dev/null \
  -F 'file=@media/square.png' -F 'width=128' -F 'height=128' \
  http://127.0.0.1:8000/image/resize | grep -iE 'HTTP/|content-type|x-ffmpeg-backend'
```

Expected: successful response and `X-FFmpeg-Backend: remote`.

## 8. FFmpeg shutdown / SIGTERM behaviour

Measure the time taken to stop FFmpeg. This command stops that service; start it again afterwards:

```bash
/usr/bin/time -f 'elapsed=%e seconds; exit=%x' docker compose stop -t 10 ffmpeg
```

Inspect the stopped container:

```bash
docker compose ps -a ffmpeg
docker inspect "$(docker compose ps -aq ffmpeg | head -n 1)" \
  --format 'ExitCode={{.State.ExitCode}} OOMKilled={{.State.OOMKilled}} FinishedAt={{.State.FinishedAt}}'
```

Expected after `init: true`: shutdown should complete promptly rather than consuming the full 10-second grace period. Exit code `137` usually indicates SIGKILL; `143` commonly indicates SIGTERM. Use elapsed time and state together to assess the result.

Restart FFmpeg for any remaining checks:

```bash
docker compose up -d --wait ffmpeg
```

## 9. Network bindings — intentionally unchanged

The decision was to reject the loopback-binding change. Therefore, after the accepted changes, the API should retain its existing `8000:8000` mapping and FFmpeg should retain `127.0.0.1:8080:8080`:

```bash
docker compose port api 8000
docker compose port ffmpeg 8080
docker compose config | grep -A4 -B2 'ports:'
```

Expected: API published as `0.0.0.0:8000` (or equivalent all-interface binding); FFmpeg remains loopback-only on host port 8080. The API container must use `http://ffmpeg:8080`, not `localhost:8080`, for inter-container communication.

## 10. Log rotation

Inspect the active containers' logging driver and options:

```bash
for service in api ffmpeg; do
  cid="$(docker compose ps -q "$service")"
  echo "--- $service"
  docker inspect "$cid" --format 'Driver={{.HostConfig.LogConfig.Type}} Options={{json .HostConfig.LogConfig.Config}}'
done | tee outputs/ex9/logging-before.txt
```

Expected after: `json-file` with `max-size` set to `10m` and `max-file` set to `3` for both services. The daemon applies rotation as logs are written; verify configuration rather than generating huge logs just to force a rotation during the lab.

## 11. Secrets and ignore-rule hygiene

Do not create real secrets to test this. Record whether likely secret files are present in the working tree (excluding `.git`):

```bash
find . -path './.git' -prune -o -type f \( \
  -name '.env' -o -name '.env.*' -o -name '*.pem' -o -name '*.key' \
\) -print | tee outputs/ex9/secret-file-inventory-before.txt
```

Check whether the intended patterns are ignored:

```bash
for path in .env .env.local example.pem example.key .coverage htmlcov/index.html; do
  git check-ignore -v "$path" || echo "NOT IGNORED: $path"
done | tee outputs/ex9/ignore-check-before.txt
```

Check whether any matching files are already tracked:

```bash
git ls-files | grep -E '(^|/)(\.env($|\.)|[^/]+\.(pem|key)$|\.coverage$)|(^|/)htmlcov/' \
  | tee outputs/ex9/tracked-secret-like-files-before.txt || true
```

The accepted `.gitignore` cleanup should ignore `.env`, `.env.*`, `*.pem`, `*.key`, `.coverage` and `htmlcov/` (as well as Python caches). `.gitignore` does **not** stop tracking files already committed; review tracked matches separately. Never include secret contents in the report. The review found no secrets, but these checks provide a repeatable local confirmation.

## 12. Git hygiene, tracked generated outputs, labels and pull policy

Inspect the current tracked generated output files and repository size:

```bash
git ls-files outputs | tee outputs/ex9/tracked-outputs-before.txt
git ls-files | wc -l
du -sh .git outputs 2>/dev/null
```

After the accepted cleanup, confirm the intended generated outputs are no longer tracked if you chose to untrack them:

```bash
git ls-files outputs
```

If the decision is to remove generated outputs from version control while keeping local copies, the one-time command is:

```bash
git rm -r --cached outputs/
```

Only run that command if the team has agreed that **all** tracked `outputs/` files should be removed from Git; it preserves local files but stages their deletion from the repository. Add `outputs/` to `.gitignore` so they are not re-added accidentally. Merely adding the ignore rule does not untrack existing files.

Check whitespace and final newlines in edited text files:

```bash
git diff --check
tail -c 1 Dockerfile | od -An -t x1
tail -c 1 ffmpeg_ex5/Dockerfile | od -An -t x1
tail -c 1 docker-compose.yml | od -An -t x1
```

A final byte of `0a` indicates a newline at end of file. `git diff --check` should report no trailing whitespace.

Inspect Compose image/build policy and OCI labels:

```bash
docker compose config | grep -nE 'image:|pull_policy:|org\.opencontainers\.image\.'
docker image inspect practice1-api --format '{{json .Config.Labels}}'
docker image inspect practice1-ffmpeg-service --format '{{json .Config.Labels}}'
```

Expected after: service definitions include the accepted `pull_policy: build` setting (where supported by the installed Compose v2) and the images carry the agreed OCI metadata labels. Labels are metadata and do not materially reduce image size; removing tracked outputs and excluding build-context files are the changes relevant to repository/context size.

## 13. Before/after comparison checklist

Fill in this table from the saved reports. Do not invent values; use the numbers printed by your own Docker host.

| Measurement | Before | After | Expected direction/result |
|---|---:|---:|---|
| API image size (`docker image ls`) | | | May fall slightly if caches/files were copied; no FFmpeg removal expected |
| FFmpeg image size | | | Approximately unchanged; full Debian FFmpeg package retained |
| API build-context transfer | | | Significantly smaller |
| FFmpeg build-context transfer | | | Remains small |
| Second-build cached steps | | | Dependency install remains cached when requirements unchanged |
| API runtime UID | | | `10001`, non-root |
| API read-only root filesystem | | | `true` |
| `CapEff` / `NoNewPrivs` | | | capabilities dropped / no-new-privileges enabled |
| API / FFmpeg health | | | Both `healthy` |
| API / FFmpeg memory, CPU and PID limits | | | Configured as §6 |
| FFmpeg stop duration | | | Shorter; no full 10-second wait |
| Log rotation | | | `10m`, 3 files |
| API port mapping | | | Unchanged (`8000:8000`) |
| FFmpeg port mapping | | | Unchanged (`127.0.0.1:8080:8080`) |
| Pytest and endpoint regression tests | | | Pass |

## 14. Changes deliberately not made

Do not make these changes as part of this accepted set:

- Do not pin Python requirements or base-image digests; the reproducibility proposal was rejected.
- Do not remove FFmpeg from the API image or create the proposed `standalone` target solely for image-size reduction; that image-stage proposal was not among the accepted decisions.
- Do not replace Debian's full FFmpeg package with a static/minimal build.
- Do not change the API port mapping to loopback; the network-binding proposal was rejected for this local lab.
- Do not add a vulnerability scanner or rebuild policy as part of this change set.
- Do not alter `ffmpeg_ex2`'s user or command behaviour.
- Do not add application-level semaphore/concurrency code to the FFmpeg server unless separately approved. The accepted resource controls here are Compose container limits.

