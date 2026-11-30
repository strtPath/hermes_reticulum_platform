"""Shared core modules for Hermes for Reticulum.

What lives here is the code the platform adapter needs: the access-control
gate it imports, the tool-emoji table (kept for the planned step pusher), and
the bounded drop logger. The standalone bridge that once shared them is
archived on branch ``archive/hermes-reticulum-bridge``.
"""

from hermes_reticulum.core.acl import AccessControl

__all__ = ["AccessControl"]
