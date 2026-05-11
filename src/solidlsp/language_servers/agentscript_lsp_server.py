"""Salesforce Agentforce Agent Script language server (pygls).

Parses ``.agent`` files written in the Agent Script language (Salesforce Spring 2026+).
Agent Script is a whitespace-sensitive DSL for defining Agentforce agent topics,
actions, and reasoning instructions.

Provides:
  - textDocument/documentSymbol — agent/topic/action/instruction blocks as symbols
  - textDocument/definition     — ``->`` action references resolve to action definitions
  - textDocument/references     — find all usages of a topic or action
  - textDocument/rename         — rename topic/action + all ``->`` references atomically
  - textDocument/hover          — block type summary + input/output info
  - workspace/symbol            — cross-file symbol search

Agent Script syntax overview (as documented at Salesforce Spring 2026):
  - Indentation-based blocks (like Python/YAML)
  - Comments: ``#``
  - Block keywords: ``agent``, ``topic``, ``action``, ``instruction``
  - Arrow syntax: ``action_name -> TargetAction`` (calls an action)
  - Conditionals: ``if`` / ``else`` with indented bodies
  - Multiline strings: ``|`` pipe prefix

Launched as a subprocess by AgentScriptLanguageServer via ``sys.executable agentscript_lsp_server.py``.
"""

import logging
import os
import pathlib
import re

from lsprotocol import types as lsp
from pygls.lsp.server import LanguageServer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

server = LanguageServer("agentscript-language-server", "0.1.0")

# ---------------------------------------------------------------------------
# Symbol kind mapping for Agent Script block types
# ---------------------------------------------------------------------------
_BLOCK_KIND: dict[str, lsp.SymbolKind] = {
    "agent": lsp.SymbolKind.Module,
    "topic": lsp.SymbolKind.Class,
    "action": lsp.SymbolKind.Method,
    "instruction": lsp.SymbolKind.String,
    "input": lsp.SymbolKind.Field,
    "output": lsp.SymbolKind.Field,
}

# Block-header pattern: keyword followed by an identifier (with optional colon)
_BLOCK_HEADER_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<keyword>agent|topic|action|instruction|input|output)\s+(?P<name>\w[\w.-]*)[ \t]*:?[ \t]*$",
    re.MULTILINE,
)

# Arrow invocation pattern: <name> -> <TargetName> (optional arguments)
_ARROW_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<source>[\w.-]+)\s*->\s*(?P<target>[\w.-]+)",
    re.MULTILINE,
)


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

def parse_blocks(text: str) -> list[lsp.DocumentSymbol]:
    """Parse Agent Script source and return a flat list of DocumentSymbol objects."""
    symbols: list[lsp.DocumentSymbol] = []
    lines = text.split("\n")

    for m in _BLOCK_HEADER_RE.finditer(text):
        keyword = m.group("keyword")
        name = m.group("name")
        indent_len = len(m.group("indent"))

        # Determine start line/col
        start_offset = m.start()
        sl, sc = _get_line_col(text, start_offset)

        # Determine end line: next block header at the same or lesser indent, or EOF
        el = sl
        for i in range(sl + 1, len(lines)):
            stripped = lines[i]
            if not stripped or stripped[0] in (" ", "\t", "#"):
                continue  # continuation / comment / blank
            # Check indent level of non-blank line
            line_indent = len(stripped) - len(stripped.lstrip())
            if line_indent <= indent_len and stripped.lstrip():
                el = i - 1
                break
        else:
            el = len(lines) - 1

        ec = len(lines[el]) if el < len(lines) else 0

        kind = _BLOCK_KIND.get(keyword, lsp.SymbolKind.Object)
        symbols.append(
            lsp.DocumentSymbol(
                name=name,
                kind=kind,
                detail=keyword,
                range=lsp.Range(lsp.Position(sl, 0), lsp.Position(el, ec)),
                selection_range=lsp.Range(lsp.Position(sl, sc), lsp.Position(sl, sc + len(name))),
            )
        )

    return sorted(symbols, key=lambda s: s.range.start.line)


def _get_line_col(text: str, offset: int) -> tuple[int, int]:
    before = text[:offset]
    split = before.split("\n")
    return len(split) - 1, len(split[-1])


def _find_symbol_at_cursor(text: str, line: int, col: int) -> str | None:
    """Find the symbol name at the given (line, col) position."""
    lines = text.split("\n")
    if line >= len(lines):
        return None

    # Check block headers
    for m in _BLOCK_HEADER_RE.finditer(text):
        sl, _ = _get_line_col(text, m.start())
        if sl == line:
            return m.group("name")

    # Check arrow targets
    for m in _ARROW_RE.finditer(text):
        sl, _ = _get_line_col(text, m.start())
        if sl == line:
            # Return whichever identifier the cursor is on
            source_start = m.start("source") - m.start()
            target_start = m.start("target") - m.start()
            line_text = lines[line]
            if col >= m.start("target") - m.start("source"):
                return m.group("target")
            return m.group("source")

    # Word at cursor
    line_text = lines[line]
    start = col
    while start > 0 and (line_text[start - 1].isalnum() or line_text[start - 1] in "._-"):
        start -= 1
    end = col
    while end < len(line_text) and (line_text[end].isalnum() or line_text[end] in "._-"):
        end += 1
    word = line_text[start:end]
    return word if word else None


# ---------------------------------------------------------------------------
# Workspace helpers
# ---------------------------------------------------------------------------

def _get_workspace_roots() -> list[str]:
    from pygls.uris import to_fs_path

    roots: list[str] = []
    try:
        ws = server.workspace
    except (RuntimeError, AttributeError):
        return roots
    if hasattr(ws, "folders") and ws.folders:
        for folder_uri in ws.folders:
            fp = to_fs_path(folder_uri)
            if fp:
                fp = str(pathlib.Path(fp).resolve())
                if os.path.isdir(fp):
                    roots.append(fp)
    if not roots and hasattr(ws, "root_path") and ws.root_path:
        root = str(pathlib.Path(ws.root_path).resolve())
        if os.path.isdir(root):
            roots.append(root)
    return roots


def _get_all_agent_files() -> list[tuple[str, str]]:
    """Return (uri, source) for all .agent files in the workspace."""
    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    try:
        for uri, doc in server.workspace.text_documents.items():
            if uri.endswith(".agent"):
                results.append((uri, doc.source))
                from pygls.uris import to_fs_path

                fp = to_fs_path(uri) or ""
                seen.add(os.path.normcase(os.path.normpath(fp)))
    except (RuntimeError, AttributeError):
        pass

    for root in _get_workspace_roots():
        for dirpath, _dirs, files in os.walk(root):
            for fname in files:
                if not fname.endswith(".agent"):
                    continue
                full = os.path.join(dirpath, fname)
                norm = os.path.normcase(os.path.normpath(full))
                if norm in seen:
                    continue
                seen.add(norm)
                try:
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        source = fh.read()
                    results.append((pathlib.Path(full).as_uri(), source))
                except OSError:
                    pass
    return results


# ---------------------------------------------------------------------------
# LSP feature handlers
# ---------------------------------------------------------------------------

@server.feature(lsp.TEXT_DOCUMENT_DID_OPEN)
def did_open(params: lsp.DidOpenTextDocumentParams) -> None:
    pass


@server.feature(lsp.TEXT_DOCUMENT_DID_CHANGE)
def did_change(params: lsp.DidChangeTextDocumentParams) -> None:
    pass


@server.feature(lsp.TEXT_DOCUMENT_DID_CLOSE)
def did_close(params: lsp.DidCloseTextDocumentParams) -> None:
    pass


@server.feature(lsp.TEXT_DOCUMENT_DOCUMENT_SYMBOL)
def document_symbol(params: lsp.DocumentSymbolParams) -> list[lsp.DocumentSymbol]:
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        return parse_blocks(doc.source)
    except Exception as exc:
        logger.error("document_symbol error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_DEFINITION)
def definition(params: lsp.DefinitionParams) -> list[lsp.Location]:
    """Resolve ``->`` action references to the action block definition."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        # Find if cursor is on an arrow line
        for m in _ARROW_RE.finditer(source):
            sl, _ = _get_line_col(source, m.start())
            if sl == cursor_line:
                target_name = m.group("target")
                # Search for action block with that name across all .agent files
                for uri, src in _get_all_agent_files():
                    for sym in parse_blocks(src):
                        if sym.detail in ("action", "topic") and sym.name == target_name:
                            return [lsp.Location(uri=uri, range=sym.selection_range)]
        return []
    except Exception as exc:
        logger.error("definition error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_REFERENCES)
def references(params: lsp.ReferenceParams) -> list[lsp.Location]:
    """Find all ``->`` usages of the action/topic under cursor."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        target_name: str | None = None
        for sym in parse_blocks(source):
            if sym.range.start.line <= cursor_line <= sym.range.end.line:
                target_name = sym.name
                break

        if not target_name:
            return []

        results: list[lsp.Location] = []
        arrow_pattern = re.compile(
            r"^[ \t]*[\w.-]+\s*->\s*" + re.escape(target_name) + r"\b",
            re.MULTILINE,
        )
        for uri, src in _get_all_agent_files():
            for m in arrow_pattern.finditer(src):
                rl, rc = _get_line_col(src, m.start())
                results.append(
                    lsp.Location(
                        uri=uri,
                        range=lsp.Range(lsp.Position(rl, rc), lsp.Position(rl, rc + len(m.group(0)))),
                    )
                )
        return results
    except Exception as exc:
        logger.error("references error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_RENAME)
def rename(params: lsp.RenameParams) -> lsp.WorkspaceEdit | None:
    """Rename an action/topic block and all ``->`` references to it."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line
        new_name = params.new_name

        old_name: str | None = None
        for sym in parse_blocks(source):
            if sym.range.start.line <= cursor_line <= sym.range.end.line:
                old_name = sym.name
                break

        if not old_name:
            return None

        changes: dict[str, list[lsp.TextEdit]] = {}

        def add_edit(uri: str, m: re.Match, replacement: str) -> None:
            sl, sc = _get_line_col(source if uri == params.text_document.uri else "", m.start())
            el, ec = _get_line_col(source if uri == params.text_document.uri else "", m.end())
            changes.setdefault(uri, []).append(
                lsp.TextEdit(
                    range=lsp.Range(lsp.Position(sl, sc), lsp.Position(el, ec)),
                    new_text=replacement,
                )
            )

        for uri, src in _get_all_agent_files():
            # Rename block header declarations
            for m in _BLOCK_HEADER_RE.finditer(src):
                if m.group("name") == old_name:
                    sl, sc = _get_line_col(src, m.start("name"))
                    el, ec = _get_line_col(src, m.end("name"))
                    changes.setdefault(uri, []).append(
                        lsp.TextEdit(
                            range=lsp.Range(lsp.Position(sl, sc), lsp.Position(el, ec)),
                            new_text=new_name,
                        )
                    )

            # Rename -> references
            arrow_pattern = re.compile(
                r"(?<=->\s{0,20})" + re.escape(old_name) + r"\b",
                re.MULTILINE,
            )
            for m in arrow_pattern.finditer(src):
                sl, sc = _get_line_col(src, m.start())
                el, ec = _get_line_col(src, m.end())
                changes.setdefault(uri, []).append(
                    lsp.TextEdit(
                        range=lsp.Range(lsp.Position(sl, sc), lsp.Position(el, ec)),
                        new_text=new_name,
                    )
                )

        return lsp.WorkspaceEdit(changes=changes) if changes else None
    except Exception as exc:
        logger.error("rename error: %s", exc)
        return None


@server.feature(lsp.TEXT_DOCUMENT_HOVER)
def hover(params: lsp.HoverParams) -> lsp.Hover | None:
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        for sym in parse_blocks(source):
            if sym.range.start.line <= cursor_line <= sym.range.end.line:
                content = f"**{sym.name}** (`{sym.detail}`)"
                return lsp.Hover(
                    contents=lsp.MarkupContent(kind=lsp.MarkupKind.Markdown, value=content)
                )
        return None
    except Exception as exc:
        logger.error("hover error: %s", exc)
        return None


@server.feature(lsp.WORKSPACE_SYMBOL)
def workspace_symbol(params: lsp.WorkspaceSymbolParams) -> list[lsp.SymbolInformation]:
    query = params.query.lower()
    results: list[lsp.SymbolInformation] = []
    for uri, source in _get_all_agent_files():
        for sym in parse_blocks(source):
            if query in sym.name.lower():
                results.append(
                    lsp.SymbolInformation(
                        name=sym.name,
                        kind=sym.kind,
                        location=lsp.Location(uri=uri, range=sym.range),
                        container_name=sym.detail,
                    )
                )
    return results


if __name__ == "__main__":
    server.start_io()
