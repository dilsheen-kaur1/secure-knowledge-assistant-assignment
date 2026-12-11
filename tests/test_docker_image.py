"""The image build must not pull in the answer key or local secrets."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dockerignore_excludes_answer_key_and_secrets():
    ignored = {line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()}

    assert "test_questions_all.md" in ignored
    assert ".env" in ignored
    assert "eval" in ignored
    assert "tests" in ignored


def test_dockerfile_copies_only_named_paths():
    lines = [line.strip() for line in (ROOT / "Dockerfile").read_text(encoding="utf-8").splitlines()]
    copies = [line for line in lines if line.startswith("COPY ")]

    assert copies == [
        "COPY requirements.txt .",
        "COPY src/ src/",
        "COPY data/sample_docs/ data/sample_docs/",
    ]
