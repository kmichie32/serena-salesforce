"""Salesforce Apex language server using apex-jorje-lsp.jar.

The JAR is bundled inside the ``@salesforce/salesforcedx-vscode-apex`` npm package.
Serena installs that package automatically on first use and launches the JAR with Java.

Requirements:
  - Java 11 or later (``java`` must be on PATH)
  - npm (used to install the VS Code extension package containing the JAR)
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

# Version pinning: INITIAL_* is the legacy unversioned install dir; bump DEFAULT_* on upgrades.
INITIAL_APEX_VSCODE_EXT_VERSION = "60.18.0"
DEFAULT_APEX_VSCODE_EXT_VERSION = "60.18.0"

# Relative path inside the installed npm package where the LSP JAR lives.
_JAR_RELATIVE = os.path.join("node_modules", "@salesforce", "salesforcedx-vscode-apex", "out", "apex-jorje-lsp.jar")


class ApexLanguageServer(SolidLanguageServer):
    """Salesforce Apex language server backed by apex-jorje-lsp.jar.

    Supports .cls (Apex classes), .trigger (Apex triggers), and .apex (anonymous Apex).
    Requires Java 11+ and npm on PATH.
    """

    def __init__(self, config: LanguageServerConfig, repository_root_path: str, solidlsp_settings: SolidLSPSettings):
        super().__init__(
            config,
            repository_root_path,
            None,
            "apex",
            solidlsp_settings,
        )

    def _create_dependency_provider(self) -> LanguageServerDependencyProvider:
        return self.DependencyProvider(self._custom_settings, self._ls_resources_dir)

    class DependencyProvider(LanguageServerDependencyProviderSinglePath):
        def _get_or_install_core_dependency(self) -> str:
            """Install @salesforce/salesforcedx-vscode-apex via npm and return the JAR path."""
            assert shutil.which("java") is not None, (
                "java is not installed or not on PATH. "
                "Please install Java 11+ and try again. "
                "See https://adoptium.net/ for downloads."
            )
            assert shutil.which("npm") is not None, (
                "npm is not installed or not on PATH. Please install Node.js and try again."
            )

            ext_version = self._custom_settings.get("apex_vscode_ext_version", DEFAULT_APEX_VSCODE_EXT_VERSION)
            npm_registry = self._custom_settings.get("npm_registry")

            is_initial = ext_version == INITIAL_APEX_VSCODE_EXT_VERSION
            ls_dir = os.path.join(
                self._ls_resources_dir,
                "apex-lsp" if is_initial else f"apex-lsp-{ext_version}",
            )
            jar_path = os.path.join(ls_dir, _JAR_RELATIVE)

            if not os.path.exists(jar_path):
                log.info("Apex language server JAR not found at %s. Installing…", jar_path)
                deps = RuntimeDependencyCollection(
                    [
                        RuntimeDependency(
                            id="salesforcedx-vscode-apex",
                            description="Salesforce Apex VS Code extension (contains apex-jorje-lsp.jar)",
                            command=build_npm_install_command(
                                "@salesforce/salesforcedx-vscode-apex",
                                ext_version,
                                npm_registry,
                            ),
                            platform_id="any",
                        )
                    ]
                )
                deps.install(ls_dir)
                log.info("Apex language server dependencies installed.")

            if not os.path.exists(jar_path):
                raise FileNotFoundError(
                    f"apex-jorje-lsp.jar not found at {jar_path} after installation. "
                    "The package structure may have changed — check the apex_vscode_ext_version setting."
                )
            return jar_path

        def _create_launch_command(self, core_path: str) -> list[str]:
            return [
                "java",
                "-cp",
                core_path,
                "-Ddebug.internal.errors=true",
                "-Ddebug.semantic.errors=false",
                "-Ddebug.completion.statistics=false",
                "-Dlwc.typegeneration.disabled=true",
                "apex.jorje.lsp.ApexLanguageServerLauncher",
            ]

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
                    "didChangeConfiguration": {"dynamicRegistration": True},
                    "symbol": {"dynamicRegistration": True},
                },
            },
            "initializationOptions": {},
        }

    def _get_wait_time_for_cross_file_referencing(self) -> float:
        # Apex indexing can be slow on large orgs; give it a generous buffer.
        return 5.0

    def _start_server(self) -> None:
        """Start the Apex language server and wait for it to finish indexing."""
        indexed = threading.Event()

        def do_nothing(params: Any) -> None:
            return

        def register_capability_handler(params: Any) -> None:
            return

        def window_log_message(msg: dict) -> None:
            log.info("Apex LSP: window/logMessage: %s", msg)
            # The Apex server logs "Apex Language Server started and ready" when done indexing.
            message_text = msg.get("message", "") if isinstance(msg, dict) else str(msg)
            if "started and ready" in message_text.lower() or "indexing complete" in message_text.lower():
                indexed.set()

        self.server.on_request("client/registerCapability", register_capability_handler)
        self.server.on_notification("window/logMessage", window_log_message)
        self.server.on_notification("$/progress", do_nothing)
        self.server.on_notification("textDocument/publishDiagnostics", do_nothing)

        log.info("Starting Apex language server process")
        self.server.start()

        init_params = self._get_initialize_params(self.repository_root_path)
        log.debug("Sending initialize request to Apex language server")
        init_response = self.server.send.initialize(init_params)
        log.debug("Apex initialize response: %s", init_response)

        self.server.notify.initialized({})

        log.info("Waiting for Apex language server to finish indexing (up to 120 s)…")
        if not indexed.wait(timeout=120):
            log.warning("Apex LSP did not signal readiness within 120 s; proceeding anyway.")

        log.info("Apex language server initialization complete")
