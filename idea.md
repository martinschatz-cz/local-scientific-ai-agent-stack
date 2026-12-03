# Local Scientific AI Agent Stack
**Ollama + Open WebUI + Open Terminal + JupyterLab + K-Dense Scientific Agent Skills**

This guide sets up a 100% open-source, self-hosted scientific research environment in Docker. It pairs local LLMs via **Ollama** and **Open WebUI** with **Open Terminal** (for autonomous bash/filesystem access to K-Dense `SKILL.md` protocols and helper scripts) and **JupyterLab** (for interactive notebook inspection and execution) sharing a unified workspace and Python environment.

---

## Architecture Overview

| Service | Container | Purpose | Port |
| :--- | :--- | :--- | :--- |
| **Ollama** | `ollama` | Local LLM inference engine | `11434` (internal) |
| **Open WebUI** | `open-webui` | Chat interface, RAG/Knowledge, and tool-calling orchestrator | `3000` |
| **Open Terminal** | `open-terminal` | Autonomous bash/Python sandbox with access to K-Dense skills | `8000` (internal) |
| **JupyterLab** | `jupyter` | Interactive notebook server sharing the exact same workspace | `8888` |

### Shared Volume Mapping
* `./workspace` $\rightarrow$ Mounted to `/home/user/workspace` (Open Terminal) and `/home/jovyan/work` (JupyterLab) for shared datasets, scripts, and `.ipynb` notebooks.
* `./scientific-agent-skills` $\rightarrow$ Mounted read-only (`:ro`) into both containers so the agent and notebooks can reference `SKILL.md` protocols and helper scripts.

---

## 1. Prerequisites

* **Docker** and **Docker Compose v2+** (`docker compose version`)
* **Git**
* **Hardware:**
  * Minimum: 16 GB RAM (for 7B–14B quantized models on CPU/GPU)
  * Recommended: NVIDIA GPU with 16 GB–24 GB+ VRAM (for 14B–32B models) + [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)

---

## 2. Project Setup & Repository Clone

Create a project directory, clone the K-Dense scientific skills repository, and create the shared `workspace` folder:

```bash
mkdir -p ~/scientific-ai && cd ~/scientific-ai
git clone [https://github.com/K-Dense-AI/scientific-agent-skills.git](https://github.com/K-Dense-AI/scientific-agent-skills.git)
mkdir -p workspace
```

Your directory structure should look like this:

```text
~/scientific-ai/
├── docker-compose.yml
├── Dockerfile.terminal
├── Dockerfile.jupyter
├── scientific-agent-skills/
└── workspace/
```

---

## 3. Docker Configuration Files

### A. `Dockerfile.terminal` (Agent Execution Environment)
Pre-installs core scientific, bioinformatics, cheminformatics, and notebook-generation libraries into Open Terminal so packages persist across container restarts.

Create `Dockerfile.terminal`:

```dockerfile
FROM ghcr.io/open-webui/open-terminal:latest

USER root

RUN pip install --no-cache-dir \
    biopython \
    rdkit \
    scanpy \
    anndata \
    pandas \
    numpy \
    scipy \
    scikit-learn \
    matplotlib \
    seaborn \
    statsmodels \
    nbformat \
    nbconvert \
    jupytext \
    papermill

USER user
```

### B. `Dockerfile.jupyter` (Interactive Notebook Environment)
Matches the exact Python packages available to the agent so any generated `.ipynb` file runs identically in JupyterLab.

Create `Dockerfile.jupyter`:

```dockerfile
FROM quay.io/jupyter/scipy-notebook:latest

RUN pip install --no-cache-dir \
    biopython \
    rdkit \
    scanpy \
    anndata \
    statsmodels \
    jupytext \
    papermill
```

### C. `docker-compose.yml`
Create `docker-compose.yml` in `~/scientific-ai`:

```yaml
services:
  ollama:
    image: ollama/ollama:latest
    container_name: ollama
    restart: unless-stopped
    volumes:
      - ollama_data:/root/.ollama
    # Uncomment the block below if you have an NVIDIA GPU:
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: all
    #           capabilities: [gpu]

  open-webui:
    image: ghcr.io/open-webui/open-webui:main
    container_name: open-webui
    restart: unless-stopped
    ports:
      - "3000:8080"
    environment:
      - OLLAMA_BASE_URL=http://ollama:11434
      - ENABLE_TOOL_SERVERS=True
    volumes:
      - open_webui_data:/app/backend/data
    depends_on:
      - ollama
      - open-terminal
      - jupyter

  open-terminal:
    build:
      context: .
      dockerfile: Dockerfile.terminal
    container_name: open-terminal
    restart: unless-stopped
    environment:
      - OPEN_TERMINAL_API_KEY=change-this-terminal-key
    volumes:
      - ./workspace:/home/user/workspace
      - ./scientific-agent-skills:/home/user/scientific-agent-skills:ro

  jupyter:
    build:
      context: .
      dockerfile: Dockerfile.jupyter
    container_name: jupyter
    restart: unless-stopped
    ports:
      - "8888:8888"
    environment:
      - JUPYTER_TOKEN=change-this-jupyter-token
    volumes:
      - ./workspace:/home/jovyan/work
      - ./scientific-agent-skills:/home/jovyan/scientific-agent-skills:ro

volumes:
  ollama_data:
  open_webui_data:
```

> **Security Note:** Replace `change-this-terminal-key` and `change-this-jupyter-token` with strong secrets before starting the stack.

---

## 4. Build, Launch, and Pull Models

1. **Build the custom images and start all containers:**
   ```bash
   docker compose up -d --build
   ```

2. **Pull a tool-capable local LLM into Ollama:**
   Scientific skills require strong instruction-following and native function calling. Choose based on your available VRAM/RAM:
   ```bash
   # Recommended (24GB+ VRAM):
   docker exec -it ollama ollama pull qwen3:32b

   # Mid-range (12GB-16GB VRAM):
   docker exec -it ollama ollama pull qwen3:14b

   # Alternative coding-focused model:
   docker exec -it ollama ollama pull qwen2.5-coder:32b
   ```

---

## 5. Configure Open WebUI

### Step 5.1: Connect Open Terminal (Agent Shell & File Access)
1. Open **http://localhost:3000** in your browser and create your admin account.
2. Click your profile icon (bottom-left) $\rightarrow$ **Admin Panel** $\rightarrow$ **Settings** $\rightarrow$ **Integrations**.
3. Locate **Open Terminal** (under *Machines*) and click **`+`**:
   * **URL:** `http://open-terminal:8000`
   * **API Key:** `change-this-terminal-key`
   * **Auth:** `Bearer`
4. Click the test/refresh icon to confirm a green connection status, then click **Save**.

### Step 5.2: (Optional) Connect Jupyter as Native Code Interpreter
*Note: Open WebUI uses either **Open Terminal** OR **Code Interpreter** per chat session. Use Open Terminal as your primary mode so the agent can browse `SKILL.md` files; configure Jupyter here only if you occasionally want direct kernel execution without shell access.*

1. Go to **Admin Panel** $\rightarrow$ **Settings** $\rightarrow$ **Code Execution**.
2. Enable **Code Interpreter** and set **Code Interpreter Engine** to `Jupyter`.
3. Fill in:
   * **Jupyter URL:** `http://jupyter:8888`
   * **Jupyter Auth:** `Token`
   * **Jupyter Token:** `change-this-jupyter-token`
4. Click **Save**.

### Step 5.3: Create the "Scientific Research Agent" Model Profile
1. Navigate to **Workspace** $\rightarrow$ **Models** $\rightarrow$ **+ Create a Model**.
2. **Name:** `Scientific Research Agent`
3. **Base Model:** Select `qwen3:32b` (or your pulled model).
4. **System Prompt:** Paste the following instructions:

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

5. Expand **Advanced Params** and set:
   * **Function Calling:** `Native`
   * **Context Length (`num_ctx`):** `32768` *(prevents truncation of long `SKILL.md` files)*
6. Click **Save & Update**.

---

## 6. Daily Usage Workflows

### Workflow A: Autonomous Scientific Analysis + Notebook Generation
1. In **Open WebUI** (`http://localhost:3000`), start a new chat and select **Scientific Research Agent**.
2. In the chat input bar, click the **Machine/Terminal icon** and select your **Open Terminal** instance.
3. Drop input data files into `~/scientific-ai/workspace/` (or upload them via the Open WebUI terminal file drawer).
4. Prompt the agent:
   > *"Check the K-Dense skills for cheminformatics/RDKit, analyze `workspace/compounds.sdf`, filter by Lipinski's Rule of Five, and save an executed Jupyter notebook at `workspace/lipinski_analysis.ipynb`."*
5. Open **JupyterLab** (`http://localhost:8888/lab?token=change-this-jupyter-token`), navigate to `work/lipinski_analysis.ipynb`, and interactively inspect or extend the executed notebook.

### Workflow B: Updating K-Dense Skills
To pull the latest skills from GitHub without rebuilding containers:

```bash
cd ~/scientific-ai/scientific-agent-skills
git pull origin main
```

Changes are immediately visible inside both `open-terminal` and `jupyter` via the read-only volume mount.

---

## 7. Troubleshooting

| Issue | Fix |
| :--- | :--- |
| **Model ignores `SKILL.md` or outputs code without running it** | Verify **Function Calling** is set to `Native` in Model Advanced Params and the **Open Terminal** icon is toggled ON in the chat bar. |
| **Model forgets instructions midway through long skills** | Increase `num_ctx` to `32768` in Model Advanced Params, or switch to a 14B/32B+ model (`qwen3:32b`). |
| **`ModuleNotFoundError` in Open Terminal or Jupyter** | Add the missing package to both `Dockerfile.terminal` and `Dockerfile.jupyter`, then run `docker compose up -d --build`. |
| **Permission denied writing to `/home/user/workspace`** | Ensure `./workspace` on the host is writable (`chmod 777 ~/scientific-ai/workspace` on Linux if UID/GID differs between host and container). |