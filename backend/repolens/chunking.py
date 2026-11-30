"""Build line-addressable chunks from source files."""

from dataclasses import asdict, dataclass
from pathlib import PurePosixPath

import tree_sitter_javascript
import tree_sitter_python
import tree_sitter_typescript
from tree_sitter import Language, Parser

PARSERS = {
    ".py": tree_sitter_python.language,
    ".js": tree_sitter_javascript.language,
    ".jsx": tree_sitter_javascript.language,
    ".ts": tree_sitter_typescript.language_typescript,
    ".tsx": tree_sitter_typescript.language_tsx,
}
DEFINITIONS = {"function_definition", "class_definition", "function_declaration",
               "class_declaration", "method_definition", "export_statement", "decorated_definition"}
MAX_LINES = 45
MAX_CHARS = 4_000


@dataclass(frozen=True)
class Chunk:
    path: str
    start: int
    end: int
    text: str

    def source(self, repo):
        result = asdict(self)
        result.pop("text")
        from urllib.parse import quote

        result["url"] = (f"{repo['url']}/blob/{repo['sha']}/{quote(self.path, safe='/')}"
                         f"#L{self.start}-L{self.end}") if not repo["demo"] else None
        return result


def split(path: str, text: str) -> list[Chunk]:
    lines = text.splitlines()
    boundaries = {0, len(lines)}
    if grammar := PARSERS.get(PurePosixPath(path).suffix.lower()):
        tree = Parser(Language(grammar())).parse(text.encode())
        for node in tree.root_node.named_children:
            if node.type in DEFINITIONS:
                boundaries.add(node.start_point.row)
                boundaries.add(min(len(lines), node.end_point.row + bool(node.end_point.column)))

    result = []
    edges = sorted(boundaries)
    for first, stop in zip(edges, edges[1:]):
        start = first
        while start < stop:
            end = start
            size = 0
            while end < min(stop, start + MAX_LINES):
                length = min(len(lines[end]), MAX_CHARS) + 1
                if end > start and size + length > MAX_CHARS:
                    break
                size += length
                end += 1
            snippet = "\n".join(line[:MAX_CHARS] for line in lines[start:end])
            if snippet.strip():
                result.append(Chunk(path, start + 1, end, snippet))
            start = end
    return result
