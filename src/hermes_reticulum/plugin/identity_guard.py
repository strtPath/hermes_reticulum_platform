"""Process-wide guards for one mesh identity per Hermes profile (Card A17).

Three things live here so the transport can stay focused on RNS/LXMF:

- ``IdentityInUse`` and ``RnsInstanceConflict``: the two named, non-retryable
  configuration errors this card introduces.
- A process registry + exclusive ``flock`` on ``<storage>/gateway_identity.lock``
  that refuses a second adapter resolving an already-held storage path.  The
  ``flock`` is what makes the check correct across processes too; the registry
  adds the owning profile name for the common same-process case.
- The record of the one live RNS instance's effective settings
  (``rns_config_path`` and ``require_shared_instance``) and the profile that
  owns them, so a later adapter asking for different settings is refused
  instead of quietly reusing an instance configured another way (D2).

Module state is process-wide by design.  Tests reset it through
``reset_process_state_for_tests`` so one test's fake RNS singleton cannot leak
into the next.
"""

from __future__ import annotations

import errno
import fcntl
import os
import threading

IDENTITY_LOCK_FILENAME = "gateway_identity.lock"


def profile_label(value: str | None) -> str:
    """The operator-facing profile name: ``None``/blank/``default`` -> default."""
    if isinstance(value, str):
        name = value.strip()
        if name and name != "default":
            return name
    return "default"


def _norm_path(path: str | os.PathLike[str]) -> str:
    return os.path.realpath(os.path.abspath(os.path.expanduser(str(path))))


class IdentityInUse(RuntimeError):  # noqa: N818 — card A17's named error
    """A second adapter resolved a storage path another adapter already holds."""

    code = "identity_in_use"

    def __init__(
        self,
        *,
        path: str,
        owner: str | None = None,
        requester: str | None = None,
        in_process: bool = True,
    ) -> None:
        self.path = str(path)
        self.requester = profile_label(requester)
        self.requesting_profile = self.requester
        if in_process:
            self.owner = profile_label(owner)
            self.owner_profile = self.owner
            message = (
                "Reticulum configuration conflict (identity_in_use): storage path "
                f"{self.path} is already held by profile {self.owner} in this "
                f"process; profile {self.requester} cannot share it. Give this "
                "profile its own storage path, or turn its Reticulum platform off."
            )
        else:
            # Another process owns the lock and its profile name is unknowable:
            # say the path is in use rather than inventing an owner.
            self.owner = None
            self.owner_profile = None
            message = (
                "Reticulum configuration conflict (identity_in_use): storage path "
                f"{self.path} is already in use by another process; profile "
                f"{self.requester} cannot share it. Give this profile its own "
                "storage path, or turn its Reticulum platform off."
            )
        super().__init__(message)
        self.remedies = (
            "Give this profile its own storage path",
            "turn its Reticulum platform off",
        )


class RnsInstanceConflict(RuntimeError):  # noqa: N818 — card A17's named error
    """A later adapter asked for RNS instance settings the live one does not have."""

    code = "rns_instance_conflict"

    def __init__(
        self,
        *,
        owner: str | None,
        requester: str | None = None,
        config_path_owner: str | None,
        config_path_requested: str | None,
        shared_owner: bool,
        shared_requested: bool,
    ) -> None:
        self.owner = profile_label(owner)
        self.owner_profile = self.owner
        self.requester = profile_label(requester)
        self.requesting_profile = self.requester
        self.config_path_owner = config_path_owner
        self.config_path_requested = config_path_requested
        self.shared_owner = bool(shared_owner)
        self.shared_requested = bool(shared_requested)
        self.held = {
            "config": self.config_path_owner,
            "shared": self.shared_owner,
        }
        self.requested = {
            "config": self.config_path_requested,
            "shared": self.shared_requested,
        }
        message = (
            "Reticulum configuration conflict (rns_instance_conflict): the live "
            f"RNS instance is owned by profile {self.owner} with "
            f"rns_config_path={self.config_path_owner!r}, "
            f"require_shared_instance={self.shared_owner!r}; profile "
            f"{self.requester} asked for "
            f"rns_config_path={self.config_path_requested!r}, "
            f"require_shared_instance={self.shared_requested!r}. A profile that "
            "needs its own RNS instance runs its own gateway process."
        )
        super().__init__(message)


class _HeldIdentity:
    __slots__ = ("fd", "owner", "path")

    def __init__(self, fd: int, owner: str, path: str) -> None:
        self.fd = fd
        self.owner = owner
        self.path = path


_IDENTITY_REGISTRY_LOCK = threading.RLock()
_HELD_IDENTITIES: dict[str, _HeldIdentity] = {}


def acquire_identity_lock(
    storage_path: str | os.PathLike[str],
    *,
    owner: str | None = None,
    requester: str | None = None,
) -> int:
    """Claim ``storage_path`` for this adapter; return the held lock fd.

    Raises :class:`IdentityInUse` when another adapter in this process already
    holds the path (owner profile known) or another process holds the flock
    (owner unknown, path reported as in use).
    """
    key = _norm_path(storage_path)
    with _IDENTITY_REGISTRY_LOCK:
        held = _HELD_IDENTITIES.get(key)
        if held is not None:
            raise IdentityInUse(
                path=key,
                owner=held.owner,
                requester=requester,
                in_process=True,
            )
        lock_path = os.path.join(str(storage_path), IDENTITY_LOCK_FILENAME)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            try:
                os.close(fd)
            except OSError:
                pass
            if exc.errno in (errno.EACCES, errno.EAGAIN):
                raise IdentityInUse(
                    path=key,
                    requester=requester,
                    in_process=False,
                ) from None
            raise
        _HELD_IDENTITIES[key] = _HeldIdentity(
            fd=fd, owner=profile_label(owner), path=key
        )
        return fd


def release_identity_lock(
    storage_path: str | os.PathLike[str], fd: int | None
) -> None:
    """Release the claim owned by ``fd`` (no-op for ``None``/a stale fd)."""
    if fd is None:
        return
    key = _norm_path(storage_path)
    with _IDENTITY_REGISTRY_LOCK:
        held = _HELD_IDENTITIES.get(key)
        if held is not None and held.fd == fd:
            _HELD_IDENTITIES.pop(key, None)
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass


def held_identity_owner(storage_path: str | os.PathLike[str]) -> str | None:
    """Owner profile of a live adapter holding ``storage_path``, else ``None``."""
    key = _norm_path(storage_path)
    with _IDENTITY_REGISTRY_LOCK:
        held = _HELD_IDENTITIES.get(key)
        return held.owner if held is not None else None


def lock_held_by_another_process(storage_path: str | os.PathLike[str]) -> bool:
    """True when ``<storage>/gateway_identity.lock`` is held by another process.

    Never creates the lock file: a directory with an old identity but no lock
    file has no live holder, and row 9's warning must not write into the old
    directory on the home's behalf.
    """
    lock_path = os.path.join(str(storage_path), IDENTITY_LOCK_FILENAME)
    if not os.path.exists(lock_path):
        return False
    try:
        fd = os.open(lock_path, os.O_RDONLY)
    except OSError:
        return False
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            return exc.errno in (errno.EACCES, errno.EAGAIN)
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        except OSError:
            pass
        return False
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


class _InstanceRecord:
    __slots__ = ("config_path", "instance", "owner", "require_shared")

    def __init__(
        self,
        instance: object,
        config_path: str,
        require_shared: bool,
        owner: str,
    ) -> None:
        self.instance = instance
        self.config_path = config_path
        self.require_shared = bool(require_shared)
        self.owner = owner


_INSTANCE_LOCK = threading.RLock()
_INSTANCE_RECORD: _InstanceRecord | None = None


def check_instance_conflict(
    *,
    live_instance: object | None,
    config_path: str,
    require_shared: bool,
    owner: str | None,
    requester: str | None = None,
) -> None:
    """Raise :class:`RnsInstanceConflict` if the live instance has other settings."""
    with _INSTANCE_LOCK:
        record = _INSTANCE_RECORD
        # A stale record from an earlier process/test singleton must not block a
        # fresh instance: only the live singleton's settings are binding.
        if record is None or live_instance is None or record.instance is not live_instance:
            return
        if record.config_path != config_path or record.require_shared != bool(
            require_shared
        ):
            raise RnsInstanceConflict(
                owner=record.owner,
                requester=requester,
                config_path_owner=record.config_path,
                config_path_requested=config_path,
                shared_owner=record.require_shared,
                shared_requested=bool(require_shared),
            )


def record_instance_settings(
    *,
    instance: object,
    config_path: str,
    require_shared: bool,
    owner: str | None,
) -> _InstanceRecord:
    """Record the live instance's settings (first adapter owns it)."""
    global _INSTANCE_RECORD
    with _INSTANCE_LOCK:
        record = _INSTANCE_RECORD
        if record is None or record.instance is not instance:
            record = _InstanceRecord(
                instance=instance,
                config_path=config_path,
                require_shared=bool(require_shared),
                owner=profile_label(owner),
            )
            _INSTANCE_RECORD = record
        return record


def reset_process_state_for_tests() -> None:
    """Drop registry/record state so one test's fake singleton cannot leak.

    Closes held fds so a storage path reused by a later test is free again.
    Production code never calls this.
    """
    global _INSTANCE_RECORD
    with _INSTANCE_LOCK:
        _INSTANCE_RECORD = None
    with _IDENTITY_REGISTRY_LOCK:
        for held in list(_HELD_IDENTITIES.values()):
            try:
                fcntl.flock(held.fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(held.fd)
            except OSError:
                pass
        _HELD_IDENTITIES.clear()
