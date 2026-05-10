"""Serena-side wrapper for the Salesforce Agentforce Agent Script language server.

Launches ``agentscript_lsp_server.py`` (a pygls server) as a subprocess using
the current Python interpreter. No external dependencies required beyond pygls.
"""

import logging
import os
import pathlib
import sys
import threading

from solidlsp.ls import SolidLanguageServer
from solidlsp.ls_config import LanguageServerConfig
from solidlsp.lsp_protocol_handler.lsp_types import InitializeParams
from solidlsp.lsp_protocol_handler.server import ProcessLaunchInfo
from solidlsp.settings import SolidLSPSettings

log = logging.getLogger(__name__)

_AGENTSCRIPT_LSP_SCRIPT = os.path.join(os.path.dirname(__file__), "agentscript_lsp_server.py")


class AgentScriptLanguageServer(SolidLanguageServer):
    """Agentforce Agent Script language server (custom pygls implementation).

    Handles .agent files, providing symbols for agent/topic/action/instruction blocks,
    go-to-definition for ``->`` references, find-references, rename, and hover.
    """

    def __init__(self, config: LanguageServerConfig, repository_root_path: str, solidlsp_settings: SolidLSPSettings):
        process_launch_info = ProcessLaunchInfo(
            cmd=[sys.executable, _AGENTSCRIPT_LSP_SCRIPT],
            cwd=repository_root_path,
        )
        super().__init__(
            config,
            repository_root_path,
            process_launch_info=process_launch_info,
            language_id="agentscript",
            solidlsp_settings=solidlsp_settings,
        )
        self._server_ready = threading.Event()

    @staticmethod
    def _get_initialize_params(repository_absolute_path: str) -> InitializeParams:
        root_uri = pathlib.Path(repository_absolute_path).as_uri()
        return {  # type: ignore
            "locale": "en",
            "processId": os.getpid(),
            "rootPath": repository_absolute_path,
            "rootUri": root_uri,
            "workspaceFolders": [{"uri": root_uri, "name": os.path.basename(repository_absolute_path)}],
            "capabilities": {
                "textDocument": {
                    "synchronization": {"didSave": True, "dynamicRegistration": True},
                    "documentSymbol": {
                        "dynamicRegistration": True,
                        "hierarchicalDocumentSymbolSupport": True,
                        "symbolKind": {"valueSet": list(range(1, 27))},
                    },
                    "hover": {"dynamicRegistration": True, "contentFormat": ["markdown", "plaintext"]},
                    "references": {"dynamicRegistration": True},
                    "definition": {"dynamicRegistration": True},
                    "rename": {"dynamicRegistration": True, "prepareSupport": True},
                },
                "workspace": {
                    "workspaceFolders": True,
                    "symbol": {"dynamicRegistration": True},
                },
            },
        }

    def _start_server(self) -> None:
        def window_log_message(msg: dict) -> None:
            log.info("AgentScript LSP: %s", msg)
            self._server_ready.set()

        def do_nothing(params: dict) -> None:
            pass

        self.server.on_notification("window/logMessage", window_log_message)
        self.server.on_notification("textDocument/publishDiagnostics", do_nothing)

        log.info("Starting Agent Script language server process")
        self.server.start()

        init_params = self._get_initialize_params(self.repository_root_path)
        init_response = self.server.send.initialize(init_params)
        log.debug("AgentScript initialize response: %s", init_response)

        self.server.notify.initialized({})

        if not self._server_ready.wait(timeout=5.0):
            log.info("AgentScript server ready-signal timeout; proceeding.")
            self._server_ready.set()

        log.info("Agent Script language server initialization complete")
