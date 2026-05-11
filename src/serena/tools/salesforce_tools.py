"""Salesforce-specific MCP tools wrapping the Salesforce CLI (``sf``).

These tools are automatically available when Serena is pointed at a Salesforce
SFDX project (one containing ``sfdx-project.json`` at the root).

Prerequisites:
  - Salesforce CLI (``sf``) installed and on PATH
  - At least one authenticated org (``sf org login web`` or equivalent)

All tools return JSON-formatted output where possible, matching the ``--json``
flag behaviour of the ``sf`` CLI.
"""

import json
import shutil

from serena.tools import Tool, ToolMarkerOptional
from serena.util.shell import execute_shell_command


def _require_sf() -> None:
    """Raise a clear error if ``sf`` CLI is not available."""
    if shutil.which("sf") is None:
        raise RuntimeError(
            "Salesforce CLI (sf) is not installed or not on PATH. "
            "Install it with: npm install -g @salesforce/cli"
        )


class SfRunApexTestsTool(Tool, ToolMarkerOptional):
    """Run Apex tests in the default or a specified org and return results + coverage."""

    def apply(
        self,
        test_level: str = "RunLocalTests",
        class_names: str = "",
        org_alias: str = "",
        output_dir: str = "",
    ) -> str:
        """
        Run Apex unit tests using the Salesforce CLI and return JSON results.

        :param test_level: test scope — one of ``RunLocalTests`` (default), ``RunAllTestsInOrg``,
            ``RunSpecifiedTests``, or ``RunAllTestsInPackage``.
        :param class_names: comma-separated Apex test class names to run (used when
            test_level is ``RunSpecifiedTests``). Example: ``AccountServiceTest,OpportunityTriggerTest``
        :param org_alias: target org alias or username. Uses default org if empty.
        :param output_dir: directory to write detailed test results files. Uses temp dir if empty.
        :return: JSON with test run outcome, pass/fail counts, and per-class coverage percentages.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "apex", "run", "test", "--result-format", "json", "--synchronous"]
        cmd_parts += ["--test-level", test_level]
        if class_names:
            for cls in class_names.split(","):
                cmd_parts += ["--class-names", cls.strip()]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        if output_dir:
            cmd_parts += ["--output-dir", output_dir]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_run_apex_tests"


class SfDeployTool(Tool, ToolMarkerOptional):
    """Deploy local source metadata to a Salesforce org."""

    def apply(
        self,
        source_dir: str = "",
        metadata: str = "",
        org_alias: str = "",
        dry_run: bool = False,
    ) -> str:
        """
        Deploy staged metadata to a Salesforce org using ``sf project deploy start``.

        :param source_dir: path to the source directory or specific file to deploy,
            relative to the project root. Deploys the entire project if empty.
        :param metadata: comma-separated metadata component API names to deploy,
            e.g. ``ApexClass:AccountService,Flow:MyFlow``.
        :param org_alias: target org alias or username. Uses default org if empty.
        :param dry_run: if True, performs a validate-only deploy (no code is activated).
        :return: JSON deploy result with component counts and any errors.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "project", "deploy", "start", "--json"]
        if source_dir:
            cmd_parts += ["--source-dir", source_dir]
        if metadata:
            for m in metadata.split(","):
                cmd_parts += ["--metadata", m.strip()]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        if dry_run:
            cmd_parts.append("--dry-run")
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_deploy"


class SfRetrieveTool(Tool, ToolMarkerOptional):
    """Retrieve metadata from a Salesforce org into the local project."""

    def apply(
        self,
        source_dir: str = "",
        metadata: str = "",
        org_alias: str = "",
    ) -> str:
        """
        Retrieve metadata from a Salesforce org using ``sf project retrieve start``.

        :param source_dir: specific source directory or file to retrieve, relative to project root.
        :param metadata: comma-separated metadata component API names, e.g. ``ApexClass:AccountService``.
        :param org_alias: target org alias or username. Uses default org if empty.
        :return: JSON retrieve result with list of retrieved components.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "project", "retrieve", "start", "--json"]
        if source_dir:
            cmd_parts += ["--source-dir", source_dir]
        if metadata:
            for m in metadata.split(","):
                cmd_parts += ["--metadata", m.strip()]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_retrieve"


class SfExecuteSoqlTool(Tool, ToolMarkerOptional):
    """Execute a SOQL query against a Salesforce org and return records."""

    def apply(
        self,
        query: str,
        org_alias: str = "",
        use_tooling_api: bool = False,
    ) -> str:
        """
        Run a SOQL query against a Salesforce org.

        :param query: SOQL query string, e.g. ``SELECT Id, Name FROM Account LIMIT 10``.
        :param org_alias: target org alias or username. Uses default org if empty.
        :param use_tooling_api: if True, use the Tooling API (for metadata queries like
            ``SELECT Id, Name FROM ApexClass``).
        :return: JSON array of matching records.
        """
        _require_sf()
        cwd = self.get_project_root()
        escaped_query = query.replace('"', '\\"')
        cmd_parts = ["sf", "data", "query", "--json", "--query", f'"{escaped_query}"']
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        if use_tooling_api:
            cmd_parts.append("--use-tooling-api")
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_execute_soql"


class SfExecuteAnonymousTool(Tool, ToolMarkerOptional):
    """Execute anonymous Apex code in a Salesforce org."""

    def apply(
        self,
        apex_code: str,
        org_alias: str = "",
    ) -> str:
        """
        Execute anonymous Apex using ``sf apex run``.
        Writes the code to a temp file and passes it with ``--file``.

        :param apex_code: Apex code to execute anonymously.
        :param org_alias: target org alias or username. Uses default org if empty.
        :return: execution result including logs and any exception details.
        """
        import os
        import tempfile

        _require_sf()
        cwd = self.get_project_root()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".apex", delete=False, dir=cwd) as tmp:
            tmp.write(apex_code)
            tmp_path = tmp.name
        try:
            cmd_parts = ["sf", "apex", "run", "--json", "--file", os.path.basename(tmp_path)]
            if org_alias:
                cmd_parts += ["--target-org", org_alias]
            result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
            return result.stdout or result.stderr
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    @classmethod
    def get_name(cls) -> str:
        return "sf_execute_anonymous"


class SfDescribeObjectTool(Tool, ToolMarkerOptional):
    """Describe a Salesforce object's fields, relationships, and record types."""

    def apply(
        self,
        object_name: str,
        org_alias: str = "",
    ) -> str:
        """
        Get the full metadata description of a Salesforce object (standard or custom).

        :param object_name: API name of the object, e.g. ``Account``, ``Opportunity``, or ``My_Object__c``.
        :param org_alias: target org alias or username. Uses default org if empty.
        :return: JSON describing fields, relationships, record types, and sharing settings.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "sobject", "describe", "--json", "--sobject", object_name]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_describe_object"


class SfCheckCoverageTool(Tool, ToolMarkerOptional):
    """Get Apex code coverage percentages for all classes in an org."""

    def apply(
        self,
        class_name: str = "",
        org_alias: str = "",
        min_coverage: int = 0,
    ) -> str:
        """
        Retrieve Apex code coverage data from the org.

        :param class_name: specific Apex class name to check. Returns all classes if empty.
        :param org_alias: target org alias or username. Uses default org if empty.
        :param min_coverage: if > 0, only return classes with coverage below this threshold.
        :return: JSON array of classes with their coverage percentages.
        """
        _require_sf()
        cwd = self.get_project_root()
        # Query ApexCodeCoverageAggregate from Tooling API
        if class_name:
            soql = (
                f"SELECT ApexClassOrTrigger.Name, NumLinesCovered, NumLinesUncovered "
                f"FROM ApexCodeCoverageAggregate "
                f"WHERE ApexClassOrTrigger.Name = '{class_name}'"
            )
        else:
            soql = (
                "SELECT ApexClassOrTrigger.Name, NumLinesCovered, NumLinesUncovered "
                "FROM ApexCodeCoverageAggregate "
                "ORDER BY ApexClassOrTrigger.Name"
            )
        escaped = soql.replace('"', '\\"')
        cmd_parts = ["sf", "data", "query", "--json", "--use-tooling-api", "--query", f'"{escaped}"']
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        raw = result.stdout or result.stderr

        # Post-process: add coverage percentage and optionally filter
        if min_coverage > 0:
            try:
                data = json.loads(raw)
                records = data.get("result", {}).get("records", [])
                filtered = []
                for r in records:
                    covered = r.get("NumLinesCovered", 0)
                    uncovered = r.get("NumLinesUncovered", 0)
                    total = covered + uncovered
                    pct = round(100 * covered / total, 1) if total > 0 else 0
                    r["CoveragePercent"] = pct
                    if pct < min_coverage:
                        filtered.append(r)
                data["result"]["records"] = filtered
                return json.dumps(data, indent=2)
            except (json.JSONDecodeError, KeyError):
                pass
        return raw

    @classmethod
    def get_name(cls) -> str:
        return "sf_check_coverage"


class SfListOrgsTool(Tool, ToolMarkerOptional):
    """List all authenticated Salesforce orgs."""

    def apply(self) -> str:
        """
        List all orgs authenticated with the Salesforce CLI.

        :return: JSON listing of orgs including alias, username, type, and connection status.
        """
        _require_sf()
        cwd = self.get_project_root()
        result = execute_shell_command("sf org list --json", cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_list_orgs"


# ── Experience Cloud / Community tools ────────────────────────────────────────


class SfCommunityListTemplatesTool(Tool, ToolMarkerOptional):
    """List available Experience Cloud site templates in the target org."""

    def apply(self, org_alias: str = "") -> str:
        """
        List Experience Cloud site templates available for creating new community sites.

        :param org_alias: target org alias or username. Uses default org if empty.
        :return: JSON array of available site templates with name, publisher, and description.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "community", "list", "template", "--json"]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_community_list_templates"


class SfCommunityCreateTool(Tool, ToolMarkerOptional):
    """Create a new Experience Cloud site from a template."""

    def apply(
        self,
        name: str,
        template: str,
        url_path_prefix: str = "",
        description: str = "",
        org_alias: str = "",
    ) -> str:
        """
        Scaffold a new Experience Cloud site (community) using a site template.

        :param name: unique name for the new community site (API name, e.g. ``My_Community``).
        :param template: template name to use, from ``sf_community_list_templates``.
            Common templates: ``Build Your Own``, ``Aloha``, ``Customer Service``.
        :param url_path_prefix: URL path for the community (default derived from name).
        :param description: human-readable description of the community.
        :param org_alias: target org alias or username. Uses default org if empty.
        :return: JSON result with community URL and provisioning status.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "community", "create", "--json", "--name", name, "--template-name", template]
        if url_path_prefix:
            cmd_parts += ["--url-path-prefix", url_path_prefix]
        if description:
            cmd_parts += ["--description", description]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_community_create"


class SfCommunityPublishTool(Tool, ToolMarkerOptional):
    """Publish an Experience Cloud site to make changes live."""

    def apply(self, name: str, org_alias: str = "") -> str:
        """
        Publish an Experience Cloud community site so changes go live for end users.

        Publishes the site identified by its API name. This activates the latest
        ExperienceBundle and LWC/Aura components deployed to the org.

        :param name: API name of the community to publish (e.g. ``My_Community``).
        :param org_alias: target org alias or username. Uses default org if empty.
        :return: JSON result with publish status and community URL.
        """
        _require_sf()
        cwd = self.get_project_root()
        cmd_parts = ["sf", "community", "publish", "--json", "--name", name]
        if org_alias:
            cmd_parts += ["--target-org", org_alias]
        result = execute_shell_command(" ".join(cmd_parts), cwd=cwd, capture_stderr=True)
        return result.stdout or result.stderr

    @classmethod
    def get_name(cls) -> str:
        return "sf_community_publish"
