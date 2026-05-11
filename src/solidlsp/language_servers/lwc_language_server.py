"""Salesforce Lightning Web Components (LWC) language server.

Uses ``@salesforce/lwc-language-server`` from the lightning-language-server monorepo.
Handles .html, .js, and .css files inside ``*/lwc/*`` component bundle directories.

Provides:
  - LWC-specific HTML directive completions (lwc:if, for:each, lwc:ref, …)
  - @api / @track / @wire decorator resolution
  - Cross-component navigation (go-to-definition for component tags)
  - js-meta.xml validation
  - Inline SOQL highlighting inside Apex strings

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

INITIAL_LWC_LS_VERSION = "4.6.0"
DEFAULT_LWC_LS_VERSION = "4.6.0"


class LwcLanguageServer(SolidLanguageServer):
    """LWC language server backed by @salesforce/lwc-language-server."""

    def __init__(self, config: LanguageServerConfig, repository_root_path: str, solidlsp_settings: SolidLSPSettings):
        super().__init__(
            config,
            repository_root_path,
            None,
            "html",  # LWC HTML template language-id
            solidlsp_settings,
        )

    def _create_dependency_provider(self) -> LanguageServerDependencyProvider:
        return self.DependencyProvider(self._custom_settings, self._ls_resources_dir)

    class DependencyProvider(LanguageServerDependencyProviderSinglePath):
        def _get_or_install_core_dependency(self) -> str:
            """Install @salesforce/lwc-language-server and return the server entry point."""
            assert shutil.which("node") is not None, "node is not installed or not on PATH."
            assert shutil.which("npm") is not None, "npm is not installed or not on PATH."

            version = self._custom_settings.get("lwc_language_server_version", DEFAULT_LWC_LS_VERSION)
            npm_registry = self._custom_settings.get("npm_registry")

            is_initial = version == INITIAL_LWC_LS_VERSION
            ls_dir = os.path.join(
                self._ls_resources_dir,
                "lwc-lsp" if is_initial else f"lwc-lsp-{version}",
            )

            # Lightning Language Server ships a server.js entry point
            server_js = os.path.join(
                ls_dir,
                "node_modules",
                "@salesforce",
                "lwc-language-server",
                "lib",
                "server.js",
            )

            if not os.path.exists(server_js):
                log.info("LWC language server not found at %s. Installing…", server_js)
                deps = RuntimeDependencyCollection(
                    [
                        RuntimeDependency(
                            id="lwc-language-server",
                            description="Salesforce LWC Language Server",
                            command=build_npm_install_command(
                                "@salesforce/lwc-language-server",
                                version,
                                npm_registry,
                            ),
                            platform_id="any",
                        )
                    ]
                )
                deps.install(ls_dir)
                log.info("LWC language server installed.")

            if not os.path.exists(server_js):
                raise FileNotFoundError(
                    f"LWC language server entry point not found at {server_js}. "
                    "Check the lwc_language_server_version setting or inspect the installed package structure."
                )
            return server_js

        def _create_launch_command(self, core_path: str) -> list[str]:
            return ["node", core_path, "--stdio"]

    def is_ignored_dirname(self, dirname: str) -> bool:
        return super().is_ignored_dirname(dirname) or dirname in {".sfdx", ".sf", "__sfdc_temp__"}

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
                    "completion": {
                        "dynamicRegistration": True,
                        "completionItem": {"snippetSupport": True},
                    },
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
                    "didChangeConfiguration": {"dynamicRegistration": True},
                    "symbol": {"dynamicRegistration": True},
                },
            },
            "initializationOptions": {
                "forceLwc": True,
            },
        }

    def _get_wait_time_for_cross_file_referencing(self) -> float:
        return 3.0

    def _start_server(self) -> None:
        ready = threading.Event()

        def do_nothing(params: Any) -> None:
            return

        def register_capability_handler(params: Any) -> None:
            return

        def window_log_message(msg: dict) -> None:
            log.info("LWC LSP: %s", msg)
            ready.set()

        self.server.on_request("client/registerCapability", register_capability_handler)
        self.server.on_notification("window/logMessage", window_log_message)
        self.server.on_notification("$/progress", do_nothing)
        self.server.on_notification("textDocument/publishDiagnostics", do_nothing)

        log.info("Starting LWC language server process")
        self.server.start()

        init_response = self.server.send.initialize(self._get_initialize_params(self.repository_root_path))
        log.debug("LWC initialize response: %s", init_response)
        self.server.notify.initialized({})

        ready.wait(timeout=15)
        log.info("LWC language server initialization complete")
