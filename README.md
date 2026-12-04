# Local Scientific AI Agent Stack

A 100% open-source, self-hosted scientific research environment in Docker: local
LLMs via **Ollama** and **Open WebUI**, an **Open Terminal** machine the agent
uses for autonomous bash and filesystem work, and **JupyterLab** for interactive
inspection — all sharing one workspace, one Python environment, and the
[K-Dense `scientific-agent-skills`](https://github.com/K-Dense-AI/scientific-agent-skills)
protocol library.

---

## Architecture

| Service | Container | Purpose | Port (host) |
| :--- | :--- | :--- | :--- |
| **Ollama** | `ollama` | Local LLM inference engine | not published (internal `11434`) |
| **Open WebUI** | `open-webui` | Chat UI, RAG/Knowledge, tool-calling orchestrator | `3000` → `8080` |
| **Open Terminal** | `open-terminal` | Autonomous bash/Python sandbox with the K-Dense skills | not published (internal `8000`) |
| **JupyterLab** | `jupyter` | Interactive notebook server on the same workspace | `8888` |

Only the two services a human types into are published. `ollama` and
`open-terminal` are reachable from Open WebUI over the private `scientific`
network at `http://ollama:11434` and `http://open-terminal:8000`; use
[docker-compose.expose.yml](./docker-compose.expose.yml) if you need them on the
host.

### Shared volume mapping

| Host path | Open Terminal | JupyterLab | Mode |
| :--- | :--- | :--- | :--- |
| `./workspace` | `/home/user/workspace` | `/home/jovyan/work` | read-write |
| `./scientific-agent-skills` | `/home/user/scientific-agent-skills` | `/home/jovyan/scientific-agent-skills` | read-only |

Both containers install the **same**
[requirements-science.txt](./requirements-science.txt), which is what makes a
notebook the agent wrote and executed run identically when you open it in
JupyterLab.

```mermaid
flowchart LR
    B["Browser"] -->|":3000"| OWUI["open-webui"]
    OWUI -->|"http://ollama:11434"| OLLAMA["ollama"]
    OWUI -->|"http://open-terminal:8000 Bearer"| TERM["open-terminal"]
    OWUI -.->|"optional code interpreter http://jupyter:8888"| JUP["jupyter"]
    TERM --- WS[("workspace")]
    JUP --- WS
    SK[("scientific-agent-skills read-only")] --- TERM
    SK --- JUP
    OLLAMA --- VOL[("ollama_data")]
    OWUI --- DB[("open_webui_data")]
```

### Repository layout

```text
.
├── docker-compose.yml            # the stack
├── docker-compose.gpu.yml        # NVIDIA GPU override
├── docker-compose.expose.yml     # publish ollama + open-terminal on loopback
├── Dockerfile.terminal           # open-terminal + scientific packages
├── Dockerfile.jupyter            # scipy-notebook + scientific packages
├── requirements-science.txt      # the single shared package list
├── requirements-dev.txt          # pytest + PyYAML, for the test suite only
├── .env.example                  # copy to .env, then set the two secrets
├── tests/                        # static validation suite (pytest)
├── scientific-agent-skills/      # cloned by you, git-ignored
└── workspace/                    # shared scratch space, git-ignored
```

---

## 1. Prerequisites

* **Docker** with **Docker Compose v2+** (`docker compose version`)
* **Git**
* **Python 3.9+** with `pytest` and `PyYAML`, only for the test suite
* **Hardware**
  * Minimum: 16 GB RAM for 7B–14B quantised models on CPU
  * Recommended: NVIDIA GPU with 16–24 GB+ VRAM for 14B–32B models, plus the
    [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)

---

## 2. Setup

```bash
git clone https://github.com/K-Dense-AI/scientific-agent-skills.git
mkdir -p workspace
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```

Edit `.env` and set the two secrets — the stack refuses to start without them:

```bash
OPEN_TERMINAL_API_KEY=$(openssl rand -hex 32)
JUPYTER_TOKEN=$(openssl rand -hex 32)
```

Generate the values with any strong random source, e.g. in PowerShell:

```powershell
-join ((48..57)+(97..122) | Get-Random -Count 48 | ForEach-Object { [char]$_ })
```

Then validate the configuration before building anything:

```bash
docker compose config --quiet    # prints nothing and exits 0 when it is valid
docker compose up -d --build
docker exec -it ollama ollama pull qwen3:32b
```

### Pull a tool-capable model

Scientific skills need strong instruction following and native function calling.
Pick one that fits your VRAM/RAM:

```bash
docker exec -it ollama ollama pull qwen3:32b          # 24 GB+ VRAM
docker exec -it ollama ollama pull qwen3:14b          # 12-16 GB VRAM
docker exec -it ollama ollama pull qwen2.5-coder:32b  # coding-focused alternative
```

### GPU

The default file works on CPU-only machines. With an NVIDIA GPU, add the
override:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

To make it permanent, export `COMPOSE_FILE=docker-compose.yml:docker-compose.gpu.yml`.

### Pinning images

`Dockerfile.terminal` and `Dockerfile.jupyter` take their base image from the
`BASE_IMAGE` build argument, wired to `OPEN_TERMINAL_IMAGE` and `JUPYTER_IMAGE`
in `.env`. Change those two lines to pin a version instead of tracking `latest`.

---

## 3. Configure Open WebUI

Open <http://localhost:3000> and create the first account — it becomes the admin.

> **Important:** the connection and code-interpreter variables in
> `docker-compose.yml` only **seed** Open WebUI's database on the very first start,
> when the config table is still empty. After that Open WebUI is the
> source of truth: change connections in **Admin Panel → Settings**, not in
> `.env`. If you change `OPEN_TERMINAL_API_KEY` or `JUPYTER_TOKEN` later, update
> the matching entry in the Admin Panel and recreate the containers
> (`docker compose up -d`).

### 3.1 Open Terminal (agent shell and file access)

Already seeded by `MACHINE_CONNECTIONS` as **Open Terminal** →
`http://open-terminal:8000`, Bearer auth. Verify it at
**Admin Panel → Settings → Integrations → Open Terminal** and check for a green
connection status. To add or edit a connection there, use:

* **URL:** `http://open-terminal:8000`
* **API Key:** the value of `OPEN_TERMINAL_API_KEY`
* **Auth:** `Bearer`

### 3.2 Jupyter as code interpreter (optional)

Open WebUI uses either the **Open Terminal** machine *or* the **code
interpreter** per chat. Keep Open Terminal as your execution backend so the agent
can browse `SKILL.md` files; enable the interpreter only if you also want direct
kernel execution without a shell.

To turn it on, set `ENABLE_CODE_INTERPRETER=True` in `.env` and recreate the
`open-webui` container — or, on an existing install, do it in
**Admin Panel → Settings → Code Execution**:

* **Code Interpreter Engine:** `Jupyter`
* **Jupyter URL:** `http://jupyter:8888`
* **Jupyter Auth:** `Token`
* **Jupyter Token:** the value of `JUPYTER_TOKEN`

### 3.3 Create the "Scientific Research Agent" model profile

1. **Workspace → Models → + Create a Model**.
2. **Name:** `Scientific Research Agent`
3. **Base Model:** the model you pulled, e.g. `qwen3:32b`.
4. **System Prompt:**

```text
You are an autonomous scientific research assistant with terminal and filesystem access.
All K-Dense scientific skills are located in `/home/user/scientific-agent-skills/skills/`.

When given a scientific task:
1. Search or list `/home/user/scientific-agent-skills/skills/` to identify relevant skill folders.
2. Read the `SKILL.md` file (and any helper scripts inside `scripts/`) for the matching skill(s) before writing code.
3. Strictly follow the protocols, libraries, and validation steps specified in `SKILL.md`.
4. Execute scripts and store all outputs inside `/home/user/workspace/`.
5. When asked for a Jupyter notebook or exploratory analysis:
   - Generate a clean `.ipynb` notebook in `/home/user/workspace/` using `nbformat` or `jupytext`.
   - Execute the notebook top-to-bottom via `jupyter nbconvert --to notebook --execute --inplace <file>.ipynb` to verify all cells run cleanly without errors before responding.
```

5. Expand **Advanced Params**:
   * **Function Calling:** `Native`
   * **Context Length (`num_ctx`):** `32768` — prevents truncation of long
     `SKILL.md` files.
6. **Save & Update**.

---

## 4. Daily workflows

### A. Autonomous analysis that ends in an executed notebook

1. At <http://localhost:3000>, start a chat and select **Scientific Research Agent**.
2. Click the **Machine/Terminal** icon in the chat bar and pick **Open Terminal**.
3. Drop input data into `./workspace/` (or upload it through the terminal file drawer).
4. Prompt, for example:
   > Check the K-Dense skills for cheminformatics/RDKit, analyze
   > `workspace/compounds.sdf`, filter by Lipinski's Rule of Five, and save an
   > executed Jupyter notebook at `workspace/lipinski_analysis.ipynb`.
5. Open `http://localhost:8888/lab?token=<JUPYTER_TOKEN>`, go to
   `work/lipinski_analysis.ipynb`, and inspect or extend it.

### B. Update the K-Dense skills

```bash
cd scientific-agent-skills
git pull origin main
```

No rebuild needed — both containers see the change through the read-only mount.

### C. Add a Python package

Edit `requirements-science.txt` (one file, both images) and rebuild:

```bash
docker compose up -d --build
```

### D. Inspect the agent's environment

```bash
docker compose exec open-terminal bash          # the agent's shell
docker compose exec jupyter lab --version
docker compose logs -f open-terminal open-webui
```

---

## 5. Security notes

* Both secrets are **required**: `docker compose config` fails with
  `set OPEN_TERMINAL_API_KEY in .env` rather than starting with a placeholder.
* `.env` is git-ignored; only `.env.example` (with empty secrets) is committed.
* `ollama` and `open-terminal` are not published on the host. The expose
  override binds them to `127.0.0.1` only.
* Open Terminal ships with passwordless `sudo` inside the container and full
  outbound network access, which is what skill installs need. To restrict
  egress, uncomment `OPEN_TERMINAL_ALLOWED_DOMAINS` in `docker-compose.yml` and
  list the hosts the agent may reach (an empty value blocks all egress).
* Open WebUI's own account is the only credential that should ever leave this
  machine. Keep `OPEN_WEBUI_PORT` on loopback if you expose it through a proxy.

---

## 6. Troubleshooting

| Issue | Fix |
| :--- | :--- |
| `docker compose config` says `required variable ... is missing a value` | `.env` is missing or the secret is empty. Copy `.env.example` and fill it in. |
| Model ignores `SKILL.md` or outputs code without running it | Verify **Function Calling** is `Native` in the model's Advanced Params and the **Open Terminal** icon is toggled ON in the chat bar. |
| Model forgets instructions midway through long skills | Raise `num_ctx` to `32768` in Advanced Params, or move to a 14B/32B+ model such as `qwen3:32b`. |
| `ModuleNotFoundError` in Open Terminal or Jupyter | Add the package to `requirements-science.txt`, then `docker compose up -d --build`. |
| Permission denied writing to `/home/user/workspace` | The container runs as UID 1000. On Linux, `chmod 777 ./workspace` (or `chown 1000:1000 ./workspace`) if the host directory has a different owner. |
| Open Terminal shows a red connection in the Admin Panel | The seeded key is stale after a secret change — update it under **Admin Panel → Settings → Integrations**, or delete the `open_webui_data` volume to re-seed from scratch. |
| Jupyter asks for a token you don't recognise | Use `?token=<JUPYTER_TOKEN>` from `.env`; the URL in the container logs shows the token the server actually got. |
| `open-webui` restarts in a loop | `docker compose logs open-webui` — usually `ollama` is still pulling its model; the healthcheck gate delays startup by design. |

---

## 7. Running the tests

The suite statically validates the compose file, the Dockerfiles, the secret
handling, the volume/path parity and this README — no image builds, no network,
no Docker daemon required.

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

On this machine's Windows setup the launcher is `py`, so `py -m pytest` works too.

It checks, among other things, that:

* all four services exist, are on the `scientific` network, and have healthchecks;
* `open-webui` waits for `service_healthy` on every backend;
* the seeded `MACHINE_CONNECTIONS` payload is valid JSON and points at a real service;
* the workspace and read-only skills mounts target exactly the paths the system
  prompt tells the agent to use, and are the same host directory in both containers;
* both images install `requirements-science.txt`, and that file still contains
  every package from the original design;
* no secret value is committed and every `${VAR}` in compose is documented in
  `.env.example` (and vice versa — no dead entries);
* the README still documents every service, port, path and troubleshooting entry.

---

## 8. Upstream projects

* [ollama/ollama](https://github.com/ollama/ollama)
* [open-webui/open-webui](https://github.com/open-webui/open-webui)
* [open-webui/open-terminal](https://github.com/open-webui/open-terminal)
* [jupyter/docker-stacks](https://github.com/jupyter/docker-stacks)
* [K-Dense-AI/scientific-agent-skills](https://github.com/K-Dense-AI/scientific-agent-skills)

---

## License

MIT — see [LICENSE](./LICENSE).

