"""Salesforce SOQL/SOSL language server using @salesforce/soql-language-server.

Provides go-to-definition, document symbols, hover, and diagnostics for
standalone .soql and .sosl query files.

Requirements:
  - Node.js and npm on PATH
"""

import logging
import os
import pathlib
import shutil
import threading
from typing import Any

from solidlsp.language_servers.common import RuntimeDependency, RuntimeDependencyCollection, build_npm_install_command
from solidlsp.ls import LanguageServerDependencyProvider, LanguageServerDependencyProviderSinglePath, SolidLanguageServer
from solidlsp.ls_config import LanguageServerConfig
from solidlsp.lsp_protocol_handler.lsp_types import InitializeParams
from solidlsp.settings import SolidLSPSettings

log = logging.getLogger(__name__)

INITIAL_SOQL_LS_VERSION = "3.4.0"
DEFAULT_SOQL_LS_VERSION = "3.4.0"


class SoqlLanguageServer(SolidLanguageServer):
    """Salesforce SOQL/SOSL language server using @salesforce/soql-language-server."""

    def __init__(self, config: LanguageServerConfig, repository_root_path: str, solidlsp_settings: SolidLSPSettings):
        super().__init__(
            config,
            repository_root_path,
            None,
            "soql",
            solidlsp_settings,
        )

    def _create_dependency_provider(self) -> LanguageServerDependencyProvider:
        return self.DependencyProvider(self._custom_settings, self._ls_resources_dir)

    class DependencyProvider(LanguageServerDependencyProviderSinglePath):
        def _get_or_install_core_dependency(self) -> str:
            """Install @salesforce/soql-language-server and return the server entry-point."""
            assert shutil.which("node") is not None, "node is not installed or not on PATH."
            assert shutil.which("npm") is not None, "npm is not installed or not on PATH."

            version = self._custom_settings.get("soql_language_server_version", DEFAULT_SOQL_LS_VERSION)
            npm_registry = self._custom_settings.get("npm_registry")

            is_initial = version == INITIAL_SOQL_LS_VERSION
            ls_dir = os.path.join(
                self._ls_resources_dir,
                "soql-lsp" if is_initial else f"soql-lsp-{version}",
            )

            # The SOQL LS exposes a CLI binary called ``soql-language-server``
            bin_path = os.path.join(ls_dir, "node_modules", ".bin", "soql-language-server")
            if os.name == "nt":
                bin_path += ".cmd"

            if not os.path.exists(bin_path):
                log.info("SOQL language server not found at %s. Installing…", bin_path)
                deps = RuntimeDependencyCollection(
                    [
                        RuntimeDependency(
                            id="soql-language-server",
                            description="Salesforce SOQL/SOSL Language Server",
                            command=build_npm_install_command(
                                "@salesforce/soql-language-server",
                                version,
                                npm_registry,
                            ),
                            platform_id="any",
                        )
                    ]
                )
                deps.install(ls_dir)
                log.info("SOQL language server installed.")

            if not os.path.exists(bin_path):
                # Fall back to launching via node main entry point
                main_path = os.path.join(
                    ls_dir,
                    "node_modules",
                    "@salesforce",
                    "soql-language-server",
                    "out",
                    "server.js",
                )
                if os.path.exists(main_path):
                    return main_path
                raise FileNotFoundError(
                    f"Could not locate soql-language-server binary or server.js under {ls_dir}. "
                    "Check the soql_language_server_version setting."
                )
            return bin_path

        def _create_launch_command(self, core_path: str) -> list[str]:
            if core_path.endswith(".js"):
                return ["node", core_path, "--stdio"]
            return [core_path, "--stdio"]

    def is_ignored_dirname(self, dirname: str) -> bool:
        return super().is_ignored_dirname(dirname) or dirname in {".sfdx", ".sf"}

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
                    "synchronization": {"dynamicRegistration": True, "didSave": True},
                    "completion": {"dynamicRegistration": True, "completionItem": {"snippetSupport": True}},
                    "definition": {"dynamicRegistration": True},
                    "references": {"dynamicRegistration": True},
                    "documentSymbol": {
                        "dynamicRegistration": True,
                        "hierarchicalDocumentSymbolSupport": True,
                        "symbolKind": {"valueSet": list(range(1, 27))},
                    },
                    "hover": {
                        "dynamicRegistration": True,
                        "contentFormat": ["markdown", "plaintext"],  # type: ignore[list-item]
                    },
                    "publishDiagnostics": {"relatedInformation": True},
                },
                "workspace": {
                    "workspaceFolders": True,
                    "symbol": {"dynamicRegistration": True},
                },
            },
            "initializationOptions": {},
        }

    def _get_wait_time_for_cross_file_referencing(self) -> float:
        return 2.0

    def _start_server(self) -> None:
        ready = threading.Event()

        def do_nothing(params: Any) -> None:
            return

        def window_log_message(msg: dict) -> None:
            log.info("SOQL LSP: %s", msg)
            ready.set()

        self.server.on_notification("window/logMessage", window_log_message)
        self.server.on_notification("textDocument/publishDiagnostics", do_nothing)

        log.info("Starting SOQL language server process")
        self.server.start()

        init_response = self.server.send.initialize(self._get_initialize_params(self.repository_root_path))
        log.debug("SOQL initialize response: %s", init_response)
        self.server.notify.initialized({})

        ready.wait(timeout=10)
        log.info("SOQL language server initialization complete")
