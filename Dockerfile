FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only the app code and the sample documents go into the image. eval/ and tests/
# are not copied, so the answer key never reaches the image.
COPY src/ src/
COPY data/sample_docs/ data/sample_docs/

# Build the search index and download both local models now, so the running
# container does not need to reach the internet to search.
RUN python -c "from src.index import build_index; from src.models import Team; from src.search import search; build_index(); search('office hours', Team.GENERAL)"

RUN useradd --system --uid 10001 app \
    && chown -R app /app/data
USER app

# Set after the build step, so model downloads were allowed during the build only.
ENV HF_HUB_OFFLINE=1

EXPOSE 8000 8001

CMD ["uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]
