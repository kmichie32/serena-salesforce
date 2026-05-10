"""Salesforce Flow metadata LSP server.

Parses .flow-meta.xml files and provides LSP features:
  - textDocument/documentSymbol — all flow elements as symbols
  - textDocument/definition    — connector targetReference → element definition
  - textDocument/references    — find all connectors pointing to an element
  - textDocument/rename        — rename element name + all targetReferences atomically
  - textDocument/hover         — element type and key properties

Launched as a subprocess by FlowLanguageServer via ``sys.executable flow_lsp_server.py``.
Communicates over stdio (JSON-RPC).
"""

import logging
import os
import pathlib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from lsprotocol import types as lsp
from pygls.lsp.server import LanguageServer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

server = LanguageServer("flow-language-server", "0.1.0")

# ---------------------------------------------------------------------------
# Flow XML element types → LSP SymbolKind mapping
# ---------------------------------------------------------------------------
_ELEMENT_KIND: dict[str, lsp.SymbolKind] = {
    "decisions": lsp.SymbolKind.Function,
    "screens": lsp.SymbolKind.Interface,
    "actionCalls": lsp.SymbolKind.Method,
    "recordCreates": lsp.SymbolKind.Event,
    "recordUpdates": lsp.SymbolKind.Event,
    "recordLookups": lsp.SymbolKind.Event,
    "recordDeletes": lsp.SymbolKind.Event,
    "loops": lsp.SymbolKind.Module,
    "subflows": lsp.SymbolKind.Class,
    "assignments": lsp.SymbolKind.Variable,
    "waits": lsp.SymbolKind.Operator,
    "collectionProcessors": lsp.SymbolKind.Array,
    "transforms": lsp.SymbolKind.TypeParameter,
    "customErrors": lsp.SymbolKind.Struct,
    "start": lsp.SymbolKind.Namespace,
}

# Tags that carry a targetReference value (connectors pointing to other elements)
_CONNECTOR_TAGS = frozenset(
    [
        "connector",
        "defaultConnector",
        "faultConnector",
        "noMoreValuesConnector",
        "nextValueConnector",
        "scheduledPaths",
        "waitEvents",
    ]
)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
@dataclass
class FlowElement:
    name: str
    element_type: str
    start_line: int  # 0-based
    start_col: int
    end_line: int
    end_col: int
    detail: str


@dataclass
class ConnectorRef:
    target: str  # value of <targetReference>
    line: int  # 0-based line of the <targetReference> tag
    col: int


# ---------------------------------------------------------------------------
# XML parsing helpers
# ---------------------------------------------------------------------------

def _strip_ns(tag: str) -> str:
    """Remove XML namespace prefix from a tag name."""
    return tag.split("}")[-1] if "}" in tag else tag


def _get_line_col(source: str, char_offset: int) -> tuple[int, int]:
    """Convert a character offset to (line, col), both 0-based."""
    before = source[:char_offset]
    lines = before.split("\n")
    return len(lines) - 1, len(lines[-1])


def _find_tag_offset(source: str, element_name: str, search_from: int = 0) -> int:
    """Find the character offset of <elementName> in source."""
    pattern = re.compile(rf"<{re.escape(element_name)}\b", re.DOTALL)
    m = pattern.search(source, search_from)
    return m.start() if m else -1


def parse_flow_elements(source: str) -> list[FlowElement]:
    """Parse a .flow-meta.xml source and return all named flow elements."""
    elements: list[FlowElement] = []
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        logger.warning("Flow XML parse error: %s", exc)
        return elements

    lines = source.split("\n")

    for child in root:
        tag = _strip_ns(child.tag)
        if tag not in _ELEMENT_KIND:
            continue

        name_el = child.find("{http://soap.sforce.com/2006/04/metadata}name")
        if name_el is None:
            name_el = child.find("name")
        if name_el is None or not name_el.text:
            continue

        element_name = name_el.text.strip()

        # Find the line where this element starts in the source
        start_offset = _find_tag_offset(source, tag)
        # Narrow search: find the first <tag> block whose <name> matches element_name
        search_pos = 0
        while True:
            offset = _find_tag_offset(source, tag, search_pos)
            if offset == -1:
                break
            # Check if element_name appears shortly after this tag
            snippet = source[offset : offset + 500]
            name_pattern = re.compile(r"<name>\s*" + re.escape(element_name) + r"\s*</name>")
            if name_pattern.search(snippet):
                start_offset = offset
                break
            search_pos = offset + 1

        sl, sc = _get_line_col(source, start_offset) if start_offset >= 0 else (0, 0)

        # Find closing tag for end position
        close_tag = f"</{tag}>"
        close_offset = source.find(close_tag, start_offset)
        if close_offset >= 0:
            el, ec = _get_line_col(source, close_offset + len(close_tag))
        else:
            el, ec = sl, len(lines[sl]) if sl < len(lines) else 0

        # Build a readable detail string from key child tags
        detail_parts = [f"type: {tag}"]
        for sub_tag in ("actionType", "actionName", "object", "formula", "processMetadataValues"):
            sub_el = child.find(f"{{http://soap.sforce.com/2006/04/metadata}}{sub_tag}") or child.find(sub_tag)
            if sub_el is not None and sub_el.text:
                detail_parts.append(f"{sub_tag}: {sub_el.text.strip()}")

        elements.append(
            FlowElement(
                name=element_name,
                element_type=tag,
                start_line=sl,
                start_col=sc,
                end_line=el,
                end_col=ec,
                detail=" | ".join(detail_parts),
            )
        )

    return elements


def parse_connector_refs(source: str) -> list[ConnectorRef]:
    """Return all targetReference values and their line positions in the source."""
    refs: list[ConnectorRef] = []
    pattern = re.compile(r"<targetReference>\s*([^<]+?)\s*</targetReference>")
    for m in pattern.finditer(source):
        target = m.group(1).strip()
        line, col = _get_line_col(source, m.start())
        refs.append(ConnectorRef(target=target, line=line, col=col))
    return refs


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
            fs_path = to_fs_path(folder_uri)
            if fs_path:
                fs_path = str(pathlib.Path(fs_path).resolve())
                if os.path.isdir(fs_path):
                    roots.append(fs_path)
    if not roots and hasattr(ws, "root_path") and ws.root_path:
        root = str(pathlib.Path(ws.root_path).resolve())
        if os.path.isdir(root):
            roots.append(root)
    return roots


def _get_all_flow_files() -> list[tuple[str, str]]:
    """Return list of (uri, source_text) for all .flow-meta.xml files in the workspace."""
    results: list[tuple[str, str]] = []
    seen: set[str] = set()

    try:
        for uri, doc in server.workspace.text_documents.items():
            if uri.endswith(".flow-meta.xml"):
                results.append((uri, doc.source))
                from pygls.uris import to_fs_path

                fp = to_fs_path(uri) or ""
                seen.add(os.path.normcase(os.path.normpath(fp)))
    except (RuntimeError, AttributeError):
        pass

    for root in _get_workspace_roots():
        for dirpath, _dirs, files in os.walk(root):
            for fname in files:
                if not fname.endswith(".flow-meta.xml"):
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
        elements = parse_flow_elements(doc.source)
        symbols = []
        for el in elements:
            kind = _ELEMENT_KIND.get(el.element_type, lsp.SymbolKind.Object)
            sym = lsp.DocumentSymbol(
                name=el.name,
                kind=kind,
                detail=el.detail,
                range=lsp.Range(
                    lsp.Position(el.start_line, el.start_col),
                    lsp.Position(el.end_line, el.end_col),
                ),
                selection_range=lsp.Range(
                    lsp.Position(el.start_line, el.start_col),
                    lsp.Position(el.start_line, el.start_col + len(el.name)),
                ),
            )
            symbols.append(sym)
        return symbols
    except Exception as exc:
        logger.error("document_symbol error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_DEFINITION)
def definition(params: lsp.DefinitionParams) -> list[lsp.Location]:
    """Go to the element that a connector's targetReference points to."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        # Find if cursor is on a <targetReference> line
        ref_pattern = re.compile(r"<targetReference>\s*([^<]+?)\s*</targetReference>")
        for m in ref_pattern.finditer(source):
            ref_line, _ = _get_line_col(source, m.start())
            if ref_line == cursor_line:
                target_name = m.group(1).strip()
                # Find the element with that name in the same file
                for el in parse_flow_elements(source):
                    if el.name == target_name:
                        return [
                            lsp.Location(
                                uri=params.text_document.uri,
                                range=lsp.Range(
                                    lsp.Position(el.start_line, el.start_col),
                                    lsp.Position(el.end_line, el.end_col),
                                ),
                            )
                        ]
        return []
    except Exception as exc:
        logger.error("definition error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_REFERENCES)
def references(params: lsp.ReferenceParams) -> list[lsp.Location]:
    """Find all connector targetReferences that point to the element under cursor."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        # Find element at cursor position
        target_name: str | None = None
        for el in parse_flow_elements(source):
            if el.start_line <= cursor_line <= el.end_line:
                target_name = el.name
                break

        if target_name is None:
            return []

        results: list[lsp.Location] = []
        ref_pattern = re.compile(r"<targetReference>\s*" + re.escape(target_name) + r"\s*</targetReference>")
        for m in ref_pattern.finditer(source):
            ref_line, ref_col = _get_line_col(source, m.start())
            results.append(
                lsp.Location(
                    uri=params.text_document.uri,
                    range=lsp.Range(
                        lsp.Position(ref_line, ref_col),
                        lsp.Position(ref_line, ref_col + len(m.group(0))),
                    ),
                )
            )
        return results
    except Exception as exc:
        logger.error("references error: %s", exc)
        return []


@server.feature(lsp.TEXT_DOCUMENT_RENAME)
def rename(params: lsp.RenameParams) -> lsp.WorkspaceEdit | None:
    """Rename a flow element and all its targetReference occurrences atomically."""
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line
        new_name = params.new_name

        # Find element at cursor
        old_name: str | None = None
        for el in parse_flow_elements(source):
            if el.start_line <= cursor_line <= el.end_line:
                old_name = el.name
                break

        if old_name is None:
            return None

        edits: list[lsp.TextEdit] = []

        # Rename <name> tag value
        name_pattern = re.compile(r"<name>\s*" + re.escape(old_name) + r"\s*</name>")
        for m in name_pattern.finditer(source):
            sl, sc = _get_line_col(source, m.start())
            el, ec = _get_line_col(source, m.end())
            edits.append(
                lsp.TextEdit(
                    range=lsp.Range(lsp.Position(sl, sc), lsp.Position(el, ec)),
                    new_text=f"<name>{new_name}</name>",
                )
            )

        # Rename all targetReference values
        ref_pattern = re.compile(r"<targetReference>\s*" + re.escape(old_name) + r"\s*</targetReference>")
        for m in ref_pattern.finditer(source):
            sl, sc = _get_line_col(source, m.start())
            el2, ec2 = _get_line_col(source, m.end())
            edits.append(
                lsp.TextEdit(
                    range=lsp.Range(lsp.Position(sl, sc), lsp.Position(el2, ec2)),
                    new_text=f"<targetReference>{new_name}</targetReference>",
                )
            )

        if not edits:
            return None

        return lsp.WorkspaceEdit(changes={params.text_document.uri: edits})
    except Exception as exc:
        logger.error("rename error: %s", exc)
        return None


@server.feature(lsp.TEXT_DOCUMENT_HOVER)
def hover(params: lsp.HoverParams) -> lsp.Hover | None:
    try:
        doc = server.workspace.get_text_document(params.text_document.uri)
        source = doc.source
        cursor_line = params.position.line

        for el in parse_flow_elements(source):
            if el.start_line <= cursor_line <= el.end_line:
                content = f"**{el.name}** (`{el.element_type}`)\n\n{el.detail}"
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
    for uri, source in _get_all_flow_files():
        for el in parse_flow_elements(source):
            if query in el.name.lower():
                kind = _ELEMENT_KIND.get(el.element_type, lsp.SymbolKind.Object)
                results.append(
                    lsp.SymbolInformation(
                        name=el.name,
                        kind=kind,
                        location=lsp.Location(
                            uri=uri,
                            range=lsp.Range(
                                lsp.Position(el.start_line, el.start_col),
                                lsp.Position(el.end_line, el.end_col),
                            ),
                        ),
                        container_name=el.element_type,
                    )
                )
    return results


if __name__ == "__main__":
    server.start_io()
