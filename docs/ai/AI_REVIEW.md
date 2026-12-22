# AI_REVIEW.md — Infrastructure review (Docker, Compose, build context)

> **Nothing in this review has been applied.** No file of your project was modified. Every change below is a
> *proposal* with the reasoning and the evidence behind it, so you can accept, adapt or reject each point.
> `ex9_shell.md` contains the commands to verify the effect of every point **if you decide to apply it**
> (it works for a "before" snapshot too, so you can compare).
> The guide is now located at [`docs/exercises/practice-1/shell-scripts/ex9_shell.md`](../exercises/practice-1/shell-scripts/ex9_shell.md).
>
> This is a different file from `outputs/sem1/AI_REVIEW.md` (the Seminar 1 code review); it does not replace it.

**Reviewed:** `Dockerfile`, `ffmpeg_ex5/Dockerfile`, `ffmpeg_ex2/Dockerfile`, `docker-compose.yml`, `.dockerignore`,
`.gitignore`, `requirements*.txt`, and the runtime behaviour of `ffmpeg_ex5/server.py` and `services/ffmpeg_client.py`
that the container configuration depends on (zip: `practice_1_1.zip`).

---

## 0. How this review was done (and what I could not check)

I had no Docker daemon in my environment, so **I could not build your images or start your containers**. I did not
invent size or timing numbers for them: those are measured by `ex9_shell.md`. What I *could* do, I did:

| Check | How | Result |
|---|---|---|
| Dockerfile lint | `hadolint 2.12.0` on all three Dockerfiles | Only `DL3008` (unpinned apt versions) ×3 — see finding 12 for why I do not recommend the literal fix |
| Compose file | parsed with PyYAML, keys inspected | valid YAML; I could **not** run `docker compose config` |
| Secrets | regex scan of the working tree **and** of the added lines of the whole git history (128 tracked files) | nothing found (finding 11) |
| Python dependency size | `pip install -r requirements.txt` into a scratch dir (Python 3.12, Linux x86-64), `du` | **368 MB** installed; breakdown in finding 3 |
| Runs as non-root + read-only code | the real `app/`, `services/`, `ffmpeg_ex5/server.py` run as uid 65534 from a read-only copy, no `.pyc` writing, unwritable `HOME` | all endpoints worked, nothing written (finding 1, 8) |
| matplotlib as non-root | same, with and without `MPLCONFIGDIR` | warns and rebuilds a temp cache at every start unless `MPLCONFIGDIR` is set (finding 1) |
| PID 1 and SIGTERM | Python as PID 1 of its own PID namespace (`unshare --pid`) | ignores SIGTERM unless it installs a handler (finding 6) |
| API with no FFmpeg at all | PATH containing only `python3`, no `FFMPEG_URL` | `/image/resize` → **500**, `/ffmpeg/version` → 502, `/jpeg/encode` → 200 (finding 3) |
| Proposed Dockerfiles | `hadolint` again | clean (the two `DL3008` ignores are deliberate and commented) |

**Not verified** (so treat as proposals to test, with the matching `ex9_shell.md` step): real image sizes before/after,
the apt footprint of `ffmpeg` on Debian bookworm (my sandbox is Ubuntu, I will not quote a number), Compose behaviour
of the hardening options, the `.dockerignore` whitelist semantics, and anything about static FFmpeg builds.

---

## 1. Summary

| # | Area | Finding | Severity | Effort | Verify (ex9) |
|---|---|---|---|---|---|
| 1 | Security | API container runs as **root** | High | S | §4 |
| 2 | Resources | No CPU / memory / PID limits; one `/battle` = ~54 sequential FFmpeg runs, unbounded threads | High | S | §9 |
| 3 | Image size | API image carries FFmpeg + its dependency tree although Compose delegates to the FFmpeg container; 368 MB of Python deps | High (size) | M | §3 |
| 4 | Build context / cache | `.dockerignore` patterns only match the context root; nested `__pycache__` is copied; ~17× larger context than needed | Medium | S | §2, §7 |
| 5 | Reproducibility | Floating base tags and unpinned `requirements.txt` | Medium | M | §12 |
| 6 | Operations | FFmpeg server never receives SIGTERM as PID 1 → every stop waits 10 s then SIGKILL | Medium | S | §8 |
| 7 | Operations | No healthcheck for the API (Compose) and none baked into either image | Medium | S | §5 |
| 8 | Hardening | Writable root FS, default capabilities, privilege escalation allowed | Medium | S | §4 |
| 9 | Network | API published on all interfaces; FFmpeg service unauthenticated | Medium/Low | S | §10 |
| 10 | Operations | Container logs never rotate | Low | S | §13 |
| 11 | Secrets | None found; hygiene gaps (`.env` not ignored) | Info/Low | S | §1, §11 |
| 12 | Supply chain | No image/vuln scanning, no rebuild policy; why not to "fix" DL3008 literally | Medium | S | §1, §11 |
| 13 | Image size | FFmpeg image uses Debian's full `ffmpeg` package; the code only needs core codecs/filters | Low (optional) | M–L | §3 |
| 14 | Consistency | `ffmpeg_ex2` runs as root; its doc command works by accident | Low | S | – |
| 15 | Hygiene | trailing whitespace, template `.gitignore`, tracked `outputs/`, labels, `pull_policy` | Low | S | §1 |

Effort: S = a few lines, M = an hour of work/testing, L = a project.

## Which suggestions will be accepted and which will be rejected
1. API container runs as root
- ACCEPTED
2. No CPU / memory / PID limits; one /battle = ~54 sequential FFmpeg runs, unbounded threads
- ACCEPTED, uncontrolled testing can lead to performance issues and possible memory overflow
3. .dockerignore patterns only match the context root; nested __pycache__ is copied; ~17× larger context than needed
- ACCEPTED, WILL REDUCE FILE SIZE
4. 	Floating base tags and unpinned requirements.txt
- REJECTED. These requirements will only be loaded once, and don't create any issues with the tests and container intialization
5. FFmpeg server never receives SIGTERM as PID 1 → every stop waits 10 s then SIGKILL
- ACCEPTED: Will lead to faster loading times
6. 	No healthcheck for the API (Compose) and none baked into either image
- ACCEPTED: With the FFMPEG and API being the main containers, it would be important for both of them to have a health check 
7. 	Writable root FS, default capabilities, privilege escalation allowed
- ACCEPTED: Proper handling of root privileges will ensure safety when working with all the dependencies
8. 	API published on all interfaces; FFmpeg service unauthenticated
- REJECTED: Even though it's an important issue if the repository was deployed on a shared network, given that we're only testing this on a single local machine, there's no need to fix this
9. 	Container logs never rotate
- ACCEPTED: Avoids filling the disk
10. No image/vuln scanning, no rebuild policy; why not to "fix" DL3008 literally
- REJECTED: Proposed fix involves too many project changes for this stage.
11. FFmpeg image uses Debian's full ffmpeg package; the code only needs core codecs/filters
- REJECTED: Even though we're not using all the methods and functionalities of the ffmpeg library, it would still be convenient to keep the entire library for future tests
12. ffmpeg_ex2 runs as root; its doc command works by accident
- REJECTED: Root privileges do not pose a threat given the controlled environment under which this lab is run
13. trailing whitespace, template .gitignore, tracked outputs/, labels, pull_policy
- ACCEPTED: Code cleanup and removed redundancies can decrease file sizes

Screenshots in outputs/ex9 show the current infrastructure before and after the accepted changes

### What is already good (keep it)

* **Multi-stage with a `test` target** and dev dependencies kept out of the runtime image.
* **Layer order is right**: `requirements.txt` is copied and installed *before* the code, so code edits do not reinstall dependencies.
* `--no-install-recommends`, `rm -rf /var/lib/apt/lists/*` and `pip --no-cache-dir`: no package-manager residue in layers.
* Exec-form `CMD` (signals reach the process, no shell wrapper).
* **`ffmpeg_ex5` already runs as a non-root user** and its code directory is root-owned (not writable by the service).
* FFmpeg's port is published on **`127.0.0.1` only**; the API reaches it through the Compose network.
* Healthcheck + `depends_on: condition: service_healthy` for start-up ordering; `profiles: [test]` keeps the test service out of normal runs.
* The FFmpeg service builds from its own tiny context (`./ffmpeg_ex5`).
* No secrets in the repo, the history, the Dockerfiles or Compose (finding 11).

---

## 2. Findings in detail

### Finding 1 — The API container runs as root (High)

**Where:** `Dockerfile` (`runtime` stage has no `USER`), `docker-compose.yml` (`api`).

**Why it matters:** the API parses untrusted uploads (Pillow, NumPy, and FFmpeg when run locally). A bug in any of
those parsers becomes code execution **as root inside the container**, with a writable filesystem and Docker's
default capability set. `ffmpeg_ex5` already avoids this (user `ffmpegsvc`); the API should match.

**Proposal** (full file in Appendix A):

```dockerfile
ENV MPLCONFIGDIR=/tmp/matplotlib          # in the base stage

FROM base AS runtime
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001:10001
```

**Evidence I gathered:**

* I ran your unmodified code as uid 65534 from a **read-only** copy, with bytecode writing off and an unwritable
  `HOME`: `/health`, `/color/rgb-to-yuv`, `/image/resize`, `/image/chroma` (through the FFmpeg server, also uid 65534),
  `/jpeg/encode` and `/ffmpeg/version` all worked, with no warnings and no files written.
* **Without `MPLCONFIGDIR`** an unprivileged user gets *"Matplotlib created a temporary cache directory … it is highly
  recommended to set the MPLCONFIGDIR environment variable"* and matplotlib rebuilds a throw-away cache at **every container
  start**. Setting `MPLCONFIGDIR=/tmp/matplotlib` removes it.

**Notes / trade-offs**

* Keep the `test` stage as root: pytest and coverage write `.pytest_cache` / `.coverage` into `/code`. It is a throw-away container.
* Use a **numeric** UID so orchestrators can enforce `runAsNonRoot`.
* The code stays root-owned: the app user cannot modify its own code (good).
* The only code path that writes to the working directory is the legacy `DiscreteWaveletTransform.waveletencoder(save_path="wavelet_subbands.png")` default. The API calls it with `save_path=None` (`services/dwt.py:20`), so it is safe; `scripts/` and tests pass explicit paths.

**Verify:** `ex9_shell.md` §4 (`id`, `/proc/1/status`).

---

### Finding 2 — No resource limits, and an expensive endpoint (High)

**Where:** `docker-compose.yml` (no `mem_limit`, `cpus`, `pids_limit`); `ffmpeg_ex5/server.py`.

**Why it matters (from the code):**

* `ThreadingHTTPServer` starts one thread per connection with **no cap**.
* One `POST /battle` runs `_best_size_encode` for each codec: **30 JPEG qualities + 24 JPEG 2000 rates = 54 sequential encodes**, plus the final encodes and the PSNR/SSIM runs, each FFmpeg with a 60 s timeout.
* The API accepts uploads up to **10 MB / 16 megapixels** (`app/uploads.py`).

Several parallel requests therefore mean several large FFmpeg processes with no ceiling. Without a memory limit the
kernel OOM killer picks a victim on the **host**, not necessarily the container that misbehaved.

**Proposal** (Compose, in Appendix D): `mem_limit`, `cpus`, `pids_limit` per service, and a sized `tmpfs` for `/tmp`
(the server writes uploads and candidate encodes there; **tmpfs counts against the memory limit**).

```yaml
  ffmpeg:
    mem_limit: 1g
    cpus: 2
    pids_limit: 256
    tmpfs:
      - /tmp:size=256m
  api:
    mem_limit: 512m
    cpus: 1
    pids_limit: 128
```

The numbers are **starting values**, not measurements: tune them with `docker stats` while running a large battle
(`ex9_shell.md` §9). Watch for `OOMKilled` (a too-small limit plus `restart: unless-stopped` produces a silent restart loop).

**Optional, code-level (not an infra file, so not in the appendix):** cap concurrent FFmpeg work in `server.py`, e.g. a
`threading.BoundedSemaphore(2)` around the subprocess calls that answers `503` + `Retry-After` when full.

**Verify:** `ex9_shell.md` §9.

---

### Finding 3 — Image size: FFmpeg in the API image, and 368 MB of Python (High for size)

**3a. FFmpeg is installed in the API runtime image although Compose does not use it.**
`Dockerfile` installs `ffmpeg` in `base`, and `runtime` inherits from `base`. In the Compose setup the API sends
FFmpeg work to the `ffmpeg` container (`FFMPEG_URL`), so the binary and its whole dependency tree are dead weight
there — extra megabytes, extra CVEs, extra attack surface. The local binary is only used when `FFMPEG_URL` is unset
(`services/ffmpeg_client.py`, `services/image.py`), by the tests and by `scripts/`.

I will not quote the size of Debian's `ffmpeg` dependency tree because I could not measure it on bookworm;
`ex9_shell.md` §3 shows each layer's size (`docker history`) and the biggest installed packages.

**Proposal** (Appendix A): split the stages —

| Stage | Contains | Used by |
|---|---|---|
| `base` | Python deps + code, **no ffmpeg** | – |
| `test` | `base` + ffmpeg + pytest + tests | `docker compose --profile test run test` |
| `runtime` | `base` + non-root user + healthcheck | Compose `api` (`target: runtime`) |
| `standalone` | `runtime` + ffmpeg (**last stage = default target**) | plain `docker build .` / `docker run` as in exercise 4 |

**Important caveat I measured:** with *no* FFmpeg and *no* `FFMPEG_URL`, `/image/resize` answers a bare **HTTP 500**
(an unhandled `FileNotFoundError` from the subprocess call), `/ffmpeg/version` answers a clean 502 and `/jpeg/encode`
(pure Python) works. So the slim `runtime` target must always be run with `FFMPEG_URL` set (Compose does).
If you want that to be foolproof, either keep using `standalone` for stand-alone runs or make the code fail fast /
return 502 when no FFmpeg is available (a code change I have **not** proposed in the appendix).

**3b. The Python layer is 368 MB**, measured by installing `requirements.txt` into a scratch directory:

| Package group | Installed size | Where it is used |
|---|---|---|
| scipy (+`scipy.libs`) | **139 MB** | one import: `services/dct.py` → `scipy.fftpack` |
| numpy (+`numpy.libs`) | 66 MB | everywhere |
| matplotlib + fontTools + kiwisolver + contourpy + … | **86 MB** | only the legacy plotting in `services/wavelet.py`; imported at API start through `services/__init__.py`, but the API calls it with `save_path=None` |
| `uvicorn[standard]` extras (uvloop, httptools, watchfiles, websockets) | 22 MB | optional speed-ups |
| everything else (Pillow, PyWavelets, FastAPI, pydantic, httpx …) | ~55 MB | |

If you are willing to touch the code (this is an **optional, code-level** step, not infrastructure): replace
`scipy.fftpack` with a NumPy DCT (your `tests/test_dct.py` is the safety net) and import matplotlib lazily or move it
to a `requirements-plot.txt`. Dropping both would remove about **225 MB (≈ 61 %)** of the Python layer. Switching
`uvicorn[standard]` to plain `uvicorn` saves a further ~22 MB if you do not need uvloop/httptools.

**Not recommended:** Alpine. NumPy/SciPy/Pillow ship `manylinux` wheels, so on musl pip falls back to compiling from
source — slower builds and often *larger* images. `python:3.12-slim-bookworm` is the right base.

**Verify:** `ex9_shell.md` §3 (image sizes, layer history, package sizes inside the image).

---

### Finding 4 — `.dockerignore` only matches the context root; the context is far bigger than needed (Medium)

**Where:** `.dockerignore`.

**Facts**

* `.dockerignore` patterns are **anchored at the context root**: `__pycache__/` and `*.pyc` only match top-level paths.
  To match nested ones you need `**/__pycache__` and `**/*.pyc` (Docker's documented `**` wildcard).
* Your zip contains exactly such files: `app/__pycache__/main.cpython-310.pyc` and
  `tests/__pycache__/test_frontend.cpython-310.pyc` (the latter belongs to a test that no longer exists). Because
  `COPY app` / `COPY tests` copy those directories, bytecode compiled by **Python 3.10** (the image has 3.12) is copied
  into the image, and its content is part of the layer hash — local runs of pytest/uvicorn can invalidate cache layers
  that did not really change.
* Context size (my `tar` estimate): current rules ≈ **1.76 MB**, of which ≈ **1.67 MB** is `docs/*.png`, `*.md`,
  `docs/architecture/architecture.mmd`, `docs/ai/prompts.md` — none of which any `COPY` uses. The code the Dockerfile actually needs is ≈ **100 KB**.

**Proposal** — a *deny-by-default* whitelist (Appendix C):

```gitignore
*
!requirements.txt
!requirements-dev.txt
!pytest.ini
!app
!services
!tests
!ffmpeg_ex5/server.py
**/__pycache__
**/*.pyc
**/.pytest_cache
```

(Later rules win, so the final lines re-exclude caches inside the allowed folders.) Besides speed it is a safety net:
a stray `.env`, key or dump in the project root can no longer reach the build context.

**Other layer-cache notes**

* The current ordering is already the right one; nothing to fix there.
* *Optional speed-up:* BuildKit cache mounts (`RUN --mount=type=cache,target=/root/.cache/pip pip install …`, without
  `--no-cache-dir`). `hadolint` then reports a false positive `DL3042` that you silence with a comment. I left it out of the
  appendix to keep the proposal simple.
* *CI:* export the build cache (`docker buildx build --cache-to/--cache-from`) if you ever build in CI.
* Cosmetic: `Dockerfile:26` has trailing whitespace and the `runtime` comment lacks a blank line above it.

**Verify:** `ex9_shell.md` §2 (context size) and §7 (cache experiments, including a planted nested `.pyc`).

---

### Finding 5 — Reproducibility: floating base tags and unpinned dependencies (Medium)

**Where:** `FROM python:3.12-slim`, `FROM debian:bookworm-slim`, `requirements.txt` (bare names and `>=`).

Two builds on different days can produce different images. For reference, today's resolution in my environment was:
fastapi 0.165.2, uvicorn 0.56.0, numpy 2.5.5, scipy 1.18.1, matplotlib 3.11.2, pillow 13.0.0, httpx 0.29.0,
python-multipart 0.0.34. A new major release of any of them (NumPy 2.x ↔ SciPy compatibility is the classic one) can
break a build you did not change.

**Proposal**

1. **Pin the base images by digest** (keep the tag for readability):
   `FROM python:3.12-slim-bookworm@sha256:<digest>` — get it with `docker buildx imagetools inspect python:3.12-slim-bookworm`
   (same for `debian:bookworm-slim`). I could not fetch digests from here, so none are filled in.
2. **Lock the Python dependencies with hashes:**
   `pip-compile --generate-hashes requirements.txt -o requirements.lock` (or `uv pip compile … --generate-hashes`), then
   `pip install --no-cache-dir --require-hashes -r requirements.lock` in the Dockerfile.
   Keep `requirements.txt` as the human-edited input.
3. Let **Dependabot/Renovate** open PRs to bump digests and the lock file.

**Verify:** `ex9_shell.md` §12 (two clean builds produce an identical `pip freeze`).

---

### Finding 6 — The FFmpeg server never gets SIGTERM, so every stop takes 10 s (Medium)

**Where:** `ffmpeg_ex5/server.py` (no `signal` handling) + `docker-compose.yml` (no `init`).

**Evidence:** I ran a Python process as **PID 1 of its own PID namespace** and sent it SIGTERM: *without* a handler it
was still alive 2 s later (the kernel ignores signals with default disposition for PID 1); *with* a handler it exited
immediately. `server.py` installs none, so `docker compose stop/down` waits the full 10 s grace period and then
SIGKILLs it (exit code 137) — every time. The API is not affected (uvicorn installs its own handlers).

**Proposal (pick one):**

* `init: true` on the service (Appendix D; `docker run --init` outside Compose). Docker injects `tini` as PID 1, which forwards signals and reaps children. No rebuild needed.
* Or handle the signal in `server.py`:
  ```python
  import signal, threading
  signal.signal(signal.SIGTERM,
                lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
  ```

**Verify:** `ex9_shell.md` §8 (`time docker compose stop ffmpeg`; exit code 137 → 143/0).

---

### Finding 7 — Healthchecks (Medium)

The FFmpeg service has one (in Compose); the **API has none**, and neither image defines a `HEALTHCHECK`, so a plain
`docker run` never reports health either. `docker compose ps` therefore says "Up" for an API that may be wedged.

**Proposal:** a `HEALTHCHECK` in each Dockerfile *and* in Compose, using the interpreter already in the image (no
`curl` in the slim images, so no extra package): API → `python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"`;
FFmpeg image → the same with `python3` and port 8080 (Debian has `python3`, not `python`).
The FFmpeg server is threaded, so `/health` stays responsive while a battle runs; keep `timeout: 3s` + `retries` so a
CPU-starved moment (see finding 2) does not flap.

**Verify:** `ex9_shell.md` §5.

---

### Finding 8 — Container hardening: read-only FS, capabilities, privilege escalation (Medium)

Both services run with a writable root filesystem, Docker's default capability set and no `no-new-privileges`.
Neither service needs any of that: they bind ports > 1024, write only temp files, and (after finding 1) run unprivileged.

**Proposal** (shared via a YAML anchor, Appendix D):

```yaml
x-hardening: &hardening
  read_only: true
  tmpfs: [/tmp]
  cap_drop: [ALL]
  security_opt: ["no-new-privileges:true"]
  init: true
```

Requirements for this to work (all covered in the appendix): `PYTHONDONTWRITEBYTECODE=1`, `MPLCONFIGDIR=/tmp/matplotlib`,
`/tmp` as tmpfs (the server uses `tempfile`). My non-root/read-only emulation (finding 1) exercised exactly these constraints
with your real code. Compose-level behaviour itself is untested (no daemon): use `ex9_shell.md` §4.

---

### Finding 9 — Network exposure (Medium/Low)

* `api` publishes `8000:8000` = **all interfaces**, no authentication. Fine on a lab machine, risky on a shared network
  — and `/dwt/jpeg-battle` is a CPU amplifier (finding 2). Use `127.0.0.1:8000:8000` unless other machines must reach it.
* The FFmpeg server has **no authentication**; anyone who can reach port 8080 can trigger heavy work. Keeping it on
  `127.0.0.1` (as you do) is right; in a deployment do not publish it at all.
* *Optional production variant:* put `ffmpeg` on a Compose network with `internal: true` (no outbound Internet for the
  container that decodes untrusted images). Note that services on an internal-only network **cannot publish ports**, so
  this only works once you drop the debugging port.
* If the service ever has to be exposed, add a shared token (Docker `secrets:` file, checked by the server) rather than an environment variable.

**Verify:** `ex9_shell.md` §10.

---

### Finding 10 — Logs never rotate (Low)

Compose defaults to `json-file` without limits, and the server logs one line per request. Over time that fills the disk.
Proposal (in the anchor): `logging: { driver: json-file, options: { max-size: "10m", max-file: "3" } }`.
**Verify:** `ex9_shell.md` §13.

---

### Finding 11 — Secrets (Info / Low)

**Result: nothing found.** Method: regex scan (`password|passwd|secret|api_key|token|PRIVATE KEY|AKIA…|ghp_…|sk-…`) of the working
tree and of the *added lines* of the full git history (128 tracked files), in text mode (the first pass reported a
"binary file matches" from PNG diffs, so I re-ran it with `-a`; still nothing). No `.env`, key, or archive is tracked.
Dockerfiles and Compose contain no `ENV`/`ARG` secrets; the only environment value is `FFMPEG_URL`, which is not sensitive.
A regex scan is not a replacement for a real tool — `ex9_shell.md` §1/§11 adds `gitleaks` and `trivy` (secret scanning of the repo and of the built images).

**Hygiene suggestions**

* Add `.env`, `.env.*`, `*.pem`, `*.key` to `.gitignore` (the `.dockerignore` whitelist from finding 4 already keeps them out of builds).
* If the API ever needs a credential: Compose `secrets:` (file-based) or BuildKit `RUN --mount=type=secret` for build-time needs; never `ENV`/`ARG` (they survive in `docker history`/`docker inspect`).
* `.git` is 7 MB and `outputs/` has 67 tracked files (screenshots, generated artefacts): not a security problem, but anything ever committed stays in history.

---

### Finding 12 — Supply chain and scanning (Medium)

* `hadolint` flags only **DL3008** ("pin versions in apt-get install") in all three Dockerfiles. I **do not recommend
  the literal fix**: Debian drops superseded package versions from its mirrors, so exact apt pins make builds fail a few weeks
  later. Pin the **base image digest** instead (finding 5) and silence the rule with a justified comment
  (`# hadolint ignore=DL3008`, already in the appendix).
* Add an image scanner to your routine: `trivy image`, `grype` or `docker scout`. Removing FFmpeg from the API image
  (finding 3) and running non-root shrinks the surface it will report.
* Rebuild regularly with `docker compose build --pull` so Debian security updates are picked up (base images are not updated in place).
* Optional: `docker buildx build --sbom=true --provenance=true` for an SBOM and build provenance.

**Verify:** `ex9_shell.md` §1 and §11.

---

### Finding 13 — The FFmpeg image uses Debian's complete `ffmpeg` package (Low, optional)

`ffmpeg_ex5` installs Debian's `ffmpeg` (CLI plus the whole `libav*` stack and its media/desktop-oriented dependencies)
and `python3`. The server only needs **core** pieces that are compiled into FFmpeg itself: encoders `mjpeg`, `jpeg2000`,
`png`; filters `scale`, `format`, `psnr`, `ssim`. Options, from cheapest to most work (**none tested by me**):

1. Leave as is (it is the "official-distro" route and easy to keep patched).
2. Multi-stage with a **static FFmpeg binary** copied from a trusted static-build image pinned by digest
   (`COPY --from=<image>@sha256:… /ffmpeg /usr/local/bin/`), then check `ffmpeg -encoders | grep -E "mjpeg|jpeg2000"` and
   `ffmpeg -filters | grep -E "psnr|ssim"`. Smaller, but you now trust that image and must rebuild it for security fixes.
3. Compile a minimal FFmpeg yourself (`--disable-everything` plus only the encoders/decoders/filters above), as in the
   bonus idea of exercise 2. Smallest, but the most maintenance.

`ex9_shell.md` §3 prints the biggest installed packages in the current image so you can judge whether this is worth it.

---

### Finding 14 — `ffmpeg_ex2` (Low)

* Runs as root by default (the `ffmpeg.sh` wrapper compensates with `--user "$(id -u):$(id -g)"`, which is good). Acceptable for a
  throw-away CLI container; adding a default `USER` would be optional.
* `ENTRYPOINT ["ffmpeg"]` plus `docker run … practice1-ffmpeg ffmpeg -version` (as written in `ex_2_shell.md`) executes
  `ffmpeg ffmpeg -version`. I checked: it only works because FFmpeg handles `-version` and exits **before** it parses the stray
  word; any real command written that way fails (`Unable to choose an output format for 'ffmpeg'`). The correct form for this image is
  `docker run --rm practice1-ffmpeg -version`.

---

### Finding 15 — Small hygiene items (Low)

* `Dockerfile:26` trailing space; missing blank line before the `runtime` stage comment; `requirements.txt` has no final newline.
* `.gitignore` is a leftover Flash/Eclipse template (`*.swf`, `*.air`, `bin-debug/`…); missing `.coverage`, `htmlcov/`, `.env*`.
* `requirements-dev.txt` repeats `httpx>=0.27` (already in `requirements.txt`); harmless.
* `# syntax=docker/dockerfile:1` at the top of each Dockerfile pins the BuildKit frontend behaviour.
* OCI labels (`org.opencontainers.image.source`, `.revision`, `.created`) make images traceable.
* `image:` + `build:` in Compose: on recent Compose v2 add `pull_policy: build` so `docker compose pull` does not try to download your local-only image names from Docker Hub.

---

## 3. Suggested order of application

1. **`.dockerignore` whitelist** (finding 4) — zero risk, immediate effect.
2. **Compose hardening block** (findings 2, 6, 7, 8, 9, 10): limits, `init`, healthchecks, read-only/tmpfs, loopback ports, log rotation.
3. **Non-root API + `MPLCONFIGDIR`** (finding 1) — needs the read-only/tmpfs pieces from step 2 to work together.
4. **Stage split / slim runtime** (finding 3a) — remember the `FFMPEG_URL` caveat; keep `standalone` for exercise-4 style runs.
5. **Pin digests + lock file** (finding 5), scanning (finding 12).
6. **Optional code-level work:** lazy matplotlib / NumPy DCT instead of SciPy (3b), request cap in `server.py` (2), clean 502 instead of 500 when no FFmpeg is available (3a), static/minimal FFmpeg (13).

After each step, run the matching section of `ex9_shell.md`, and the regression block (§6) to confirm the API still behaves.

---

## Appendix — proposed files (not applied)

Each file below was checked with `hadolint` (Dockerfiles: clean, with two justified `DL3008` ignores) or parsed with PyYAML (Compose).
They have **not** been built or started. Where a digest is needed, the comment shows the command to get it.

### A. `Dockerfile` (API)

```dockerfile
# syntax=docker/dockerfile:1

# ---------- base: Python dependencies + code (no ffmpeg binary) ----------
# For reproducible builds append the digest (see AI_REVIEW.md, finding 5):
#   FROM python:3.12-slim-bookworm@sha256:<digest> AS base
FROM python:3.12-slim-bookworm AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /code

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY services ./services

# ---------- test: adds ffmpeg + pytest + the tests (throw-away, runs as root) ----------
FROM base AS test

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-dev.txt pytest.ini ./
RUN pip install --no-cache-dir -r requirements-dev.txt

COPY tests ./tests
COPY ffmpeg_ex5/server.py ./ffmpeg_ex5/server.py

CMD ["pytest", "-v", "--cov=app", "--cov=services", "--cov-report=term-missing", "--cov-fail-under=70"]

# ---------- runtime: the API only; FFmpeg runs in the other container (FFMPEG_URL) ----------
FROM base AS runtime

RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ---------- standalone: runtime + local ffmpeg, for `docker run` WITHOUT compose ----------
# Last stage = default target of a plain `docker build .` (keeps the exercise-4 behaviour).
FROM runtime AS standalone

USER root
# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
USER 10001:10001
```

### B. `ffmpeg_ex5/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1

# Pin by digest for reproducible builds: docker buildx imagetools inspect debian:bookworm-slim
FROM debian:bookworm-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg python3 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin ffmpegsvc

WORKDIR /app
COPY server.py .

USER 10001:10001
EXPOSE 8080

HEALTHCHECK --interval=10s --timeout=3s --start-period=3s --retries=3 \
    CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"]

CMD ["python3", "/app/server.py"]
```

### C. `.dockerignore`

```gitignore
# Deny everything, then allow only what the Dockerfile COPYs ("deny by default").
*

!requirements.txt
!requirements-dev.txt
!pytest.ini
!app
!services
!tests
!ffmpeg_ex5/server.py

# Re-exclude caches inside the allowed folders (patterns need ** to match nested paths)
**/__pycache__
**/*.pyc
**/.pytest_cache
```

### D. `docker-compose.yml`

```yaml
# Hardened variant of the compose file (proposal; see AI_REVIEW.md).
x-hardening: &hardening
  init: true                           # tini as PID 1: SIGTERM is delivered, children are reaped
  read_only: true                      # root filesystem is read-only ...
  tmpfs:
    - /tmp                             # ... except /tmp (tempfile, matplotlib cache)
  cap_drop:
    - ALL
  security_opt:
    - no-new-privileges:true
  logging:
    driver: json-file
    options:
      max-size: "10m"
      max-file: "3"
  restart: unless-stopped

services:
  ffmpeg:
    <<: *hardening
    build: ./ffmpeg_ex5
    image: practice1-ffmpeg-service
    tmpfs:
      - /tmp:size=256m                 # uploads/encodes are written here; tmpfs counts against mem_limit
    mem_limit: 1g                      # starting values: tune with `docker stats` under a real battle
    cpus: 2
    pids_limit: 256
    ports:
      - "127.0.0.1:8080:8080"          # debugging only; remove in production (API reaches it via the network)
    healthcheck:
      test: ["CMD", "python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health')"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 2s

  api:
    <<: *hardening
    build:
      context: .
      target: runtime                  # slim image: no ffmpeg binary, talks to the ffmpeg service
    image: practice1-api
    mem_limit: 512m
    cpus: 1
    pids_limit: 128
    ports:
      - "127.0.0.1:8000:8000"          # use "8000:8000" only if other machines must reach the API
    environment:
      FFMPEG_URL: http://ffmpeg:8080
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
      interval: 10s
      timeout: 3s
      retries: 3
      start_period: 5s
    depends_on:
      ffmpeg:
        condition: service_healthy

  test:
    build:
      context: .
      target: test
    image: practice1-test
    profiles:
      - test
```
