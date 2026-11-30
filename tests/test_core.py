"""
Tests for Hermes for Reticulum.

The ACL is the shared gate `plugin/adapter.py` imports; the version asserts
keep the two `plugin.yaml` manifests tracking `__version__`. The bridge's own
tests left with the package (archived on branch archive/hermes-reticulum-bridge,
tag bridge-archive-v0.3.1).
"""

from hermes_reticulum.core.acl import AccessControl


class TestACL:
    """Test the access control module."""

    def test_open_mode(self, monkeypatch):
        monkeypatch.setenv("HERMES_RETICULUM_ALLOW_ALL", "true")
        monkeypatch.delenv("HERMES_RETICULUM_ALLOWED_USERS", raising=False)
        monkeypatch.delenv("HERMES_RETICULUM_BLOCKED_USERS", raising=False)

        acl = AccessControl()
        assert acl.mode == "open"
        assert acl.is_allowed("aabbccdd" * 4) is True

    def test_allowlist_mode(self, monkeypatch):
        monkeypatch.setenv("HERMES_RETICULUM_ALLOW_ALL", "false")
        monkeypatch.setenv("HERMES_RETICULUM_ALLOWED_USERS", "aabbccdd" * 4)
        monkeypatch.delenv("HERMES_RETICULUM_BLOCKED_USERS", raising=False)

        acl = AccessControl()
        assert acl.mode == "allowlist"
        assert acl.is_allowed("aabbccdd" * 4) is True
        assert acl.is_allowed("11223344" * 4) is False

    def test_blocklist(self, monkeypatch):
        monkeypatch.setenv("HERMES_RETICULUM_ALLOW_ALL", "true")
        monkeypatch.setenv("HERMES_RETICULUM_BLOCKED_USERS", "deadbeef" * 4)
        monkeypatch.delenv("HERMES_RETICULUM_ALLOWED_USERS", raising=False)

        acl = AccessControl()
        assert acl.is_allowed("deadbeef" * 4) is False
        assert acl.is_allowed("aabbccdd" * 4) is True

    def test_invalid_hash_ignored(self, monkeypatch):
        monkeypatch.setenv("HERMES_RETICULUM_ALLOW_ALL", "false")
        # short=bad, toolong=bad, valid=good
        valid = "1122334411223344aabbccdd11223344"
        monkeypatch.setenv("HERMES_RETICULUM_ALLOWED_USERS", f"short,toolonghashvalue,{valid}")
        monkeypatch.delenv("HERMES_RETICULUM_BLOCKED_USERS", raising=False)

        acl = AccessControl()
        # Only the valid 32-char hash should be in the set
        assert len(acl.allowed_users) == 1


class TestVersion:
    """Test package metadata."""

    def test_version_importable(self):
        from hermes_reticulum import __version__
        assert __version__ == "0.3.1"

    def test_plugin_manifests_match_package_version(self):
        """Both plugin.yaml manifests must track __version__ (review D-note:
        five version sites hand-edited once is one too many)."""
        import re
        from pathlib import Path

        from hermes_reticulum import __version__

        manifest_paths = [
            Path(__file__).resolve().parent.parent
            / "plugins" / "reticulum" / "plugin.yaml",
            Path(__file__).resolve().parent.parent
            / "src" / "hermes_reticulum" / "mesh-tool-gate" / "plugin.yaml",
        ]
        checked = 0
        for path in manifest_paths:
            if not path.exists():
                continue  # e.g. running against an installed wheel without plugins/
            match = re.search(
                r'^version:\s*"?([^"\n]+)"?', path.read_text(), re.MULTILINE
            )
            assert match, f"no version field in {path}"
            assert match.group(1).strip() == __version__, (
                f"{path}: version {match.group(1)!r} != __version__ {__version__!r}"
            )
            checked += 1
        assert checked >= 1, "no plugin manifests found to check"
