"""Load policy Markdown and split it into sections.

Search and list_sources use only current documents. A superseded file, and an
older file that shares a doc_id with a newer current file, stays out.
"""

import re
from dataclasses import dataclass
from pathlib import Path

import frontmatter
import yaml
from yaml.loader import SafeLoader

SAMPLE_DOCS = Path(__file__).resolve().parents[1] / "data" / "sample_docs"
CHUNK_MODES = ("chapter", "subsection")
DEFAULT_CHUNK_MODE = "subsection"
_REQUIRED = ("title", "doc_id", "team", "date", "version", "status")
_HEADING = re.compile(r"^(#{2,3})[ \t]+(.+?)[ \t]*$", re.MULTILINE)
_CHAPTER = re.compile(r"^##(?!#)[ \t]+(.+?)[ \t]*$", re.MULTILINE)


class _StringLoader(SafeLoader):
    """Keep front-matter scalars as written, so 2.0 and dates stay strings."""


def _as_text(loader: yaml.Loader, node: yaml.Node) -> str:
    return loader.construct_scalar(node)  # type: ignore[attr-defined]


_StringLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_SCALAR_TAG,
    _as_text,
)


class _TextYAMLHandler(frontmatter.YAMLHandler):
    def load(self, fm: str, **kwargs: object) -> dict[str, str]:
        data = yaml.load(fm, Loader=_StringLoader)
        if not isinstance(data, dict):
            raise ValueError("Front matter must be a mapping")
        return data


@dataclass(frozen=True)
class Section:
    section_id: str
    heading: str
    parent_heading: str | None
    text: str
    level: int


@dataclass(frozen=True)
class Document:
    title: str
    doc_id: str
    team: str
    date: str
    version: str
    status: str
    source: str
    sections: tuple[Section, ...]

    @property
    def is_current(self) -> bool:
        return self.status.strip().lower() == "current"


def load_documents(directory: Path | None = None, mode: str = DEFAULT_CHUNK_MODE) -> list[Document]:
    """Read every ``*.md`` file in ``directory``. Does not filter by status."""
    root = directory or SAMPLE_DOCS
    chunk_mode = _check_mode(mode)
    documents = [
        _load_file(path, chunk_mode)
        for path in sorted(root.glob("*.md"))
        if path.is_file()
    ]
    return documents


def searchable_documents(directory: Path | None = None, mode: str = DEFAULT_CHUNK_MODE) -> list[Document]:
    """Current documents only, one per doc_id, keeping the highest version."""
    return select_searchable(load_documents(directory, mode))


def select_searchable(documents: list[Document]) -> list[Document]:
    """Drop superseded documents. When two current files share a doc_id, keep the higher version."""
    best: dict[str, Document] = {}
    for document in documents:
        if not document.is_current:
            continue
        current = best.get(document.doc_id)
        if current is None or _version_key(document.version) > _version_key(current.version):
            best[document.doc_id] = document
        elif (
            _version_key(document.version) == _version_key(current.version)
            and document.date > current.date
        ):
            best[document.doc_id] = document
    return [best[doc_id] for doc_id in sorted(best)]


def split_sections(body: str, mode: str = DEFAULT_CHUNK_MODE) -> tuple[Section, ...]:
    """Split a document into searchable chunks.

    ``subsection`` (the API default) splits on ``##`` and ``###``. A ``###`` chunk
    records the ``##`` heading above it as ``parent_heading``. A ``##`` chunk is
    kept when it has body text of its own. Empty chapter headings that only
    introduce subsections are not separate chunks.

    ``chapter`` splits only on ``##``. Each chunk keeps the ``###`` headings and
    their text inside that chapter.
    """
    if _check_mode(mode) == "chapter":
        return _split_chapters(body)
    matches = list(_HEADING.finditer(body))
    sections: list[Section] = []
    used_ids: dict[str, int] = {}
    parent: str | None = None

    for index, match in enumerate(matches):
        level = len(match.group(1))
        heading = match.group(2).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        text = body[start:end].strip()
        if level == 2:
            parent = heading
            parent_heading = None
        else:
            parent_heading = parent
        if not text:
            continue
        sections.append(
            Section(
                section_id=_unique_id(slugify(heading), used_ids),
                heading=heading,
                parent_heading=parent_heading,
                text=text,
                level=level,
            )
        )
    return tuple(sections)


def _split_chapters(body: str) -> tuple[Section, ...]:
    """One chunk per ``##`` chapter, with its ``###`` subsections left in the text."""
    matches = list(_CHAPTER.finditer(body))
    sections: list[Section] = []
    used_ids: dict[str, int] = {}
    for index, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(body)
        text = body[start:end].strip()
        if not text:
            continue
        sections.append(
            Section(
                section_id=_unique_id(slugify(heading), used_ids),
                heading=heading,
                parent_heading=None,
                text=text,
                level=2,
            )
        )
    return tuple(sections)


def _check_mode(mode: str) -> str:
    if mode not in CHUNK_MODES:
        raise ValueError(f"chunk mode must be 'chapter' or 'subsection', got {mode!r}")
    return mode


def slugify(heading: str) -> str:
    """Stable id: lowercase, punctuation to hyphens, dotted numbers kept."""
    slug = heading.strip().lower()
    slug = re.sub(r"[^a-z0-9.]+", "-", slug)
    slug = re.sub(r"-{2,}", "-", slug).strip("-.")
    return slug or "section"


def _unique_id(slug: str, used: dict[str, int]) -> str:
    count = used.get(slug, 0) + 1
    used[slug] = count
    if count == 1:
        return slug
    return f"{slug}-{count}"


def _version_key(version: str) -> tuple[int, ...]:
    parts: list[int] = []
    for piece in version.split("."):
        if not piece.isdigit():
            raise ValueError(f"Version must be numeric, got {version!r}")
        parts.append(int(piece))
    return tuple(parts)


def _load_file(path: Path, mode: str = DEFAULT_CHUNK_MODE) -> Document:
    post = frontmatter.load(path, handler=_TextYAMLHandler())
    meta = post.metadata
    missing = [key for key in _REQUIRED if not str(meta.get(key, "")).strip()]
    if missing:
        raise ValueError(f"{path.name} is missing front matter: {', '.join(missing)}")
    return Document(
        title=str(meta["title"]).strip(),
        doc_id=str(meta["doc_id"]).strip(),
        team=str(meta["team"]).strip(),
        date=str(meta["date"]).strip(),
        version=str(meta["version"]).strip(),
        status=str(meta["status"]).strip(),
        source=path.name,
        sections=split_sections(post.content, mode),
    )
