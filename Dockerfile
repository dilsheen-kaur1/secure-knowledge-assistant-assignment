FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# sentence-transformers needs torch, and the default Linux wheel on PyPI pulls in
# several GB of NVIDIA CUDA/cuDNN libraries. Both models run on the CPU, so
# install the CPU-only build from the official PyTorch index first. The next pip
# install then sees torch already satisfies "torch>=2.2" and leaves it alone.
# 2.15.0 is the version the tests ran on.
ARG TORCH_VERSION=2.15.0
COPY requirements.txt .
RUN pip install --index-url https://download.pytorch.org/whl/cpu "torch==${TORCH_VERSION}" \
    && pip install -r requirements.txt \
    && python -c "import importlib.metadata as m, torch; bad = sorted(d.metadata['Name'] for d in m.distributions() if d.metadata['Name'].lower().startswith(('nvidia', 'cuda', 'triton'))); assert torch.version.cuda is None and not bad, ('CUDA build installed', torch.__version__, bad); print('torch', torch.__version__, 'CPU only')"

# Only the app code and the sample documents go into the image. eval/ and tests/
# are not copied, so the answer key never reaches the image.
COPY src/ src/
COPY data/sample_docs/ data/sample_docs/

# Build the search index and download both local models now, so the running
# container does not need to reach the internet to search. The user and the
# ownership change are in the same layer, so the model cache is stored once.
RUN python -c "from src.index import build_index; from src.models import Team; from src.search import search; build_index(); search('office hours', Team.GENERAL)" \
    && useradd --system --uid 10001 app \
    && chown -R app /app/data
USER app

# Set after the build step, so model downloads were allowed during the build only.
ENV HF_HUB_OFFLINE=1

EXPOSE 8000 8001

CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]
