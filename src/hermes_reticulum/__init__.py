"""
Hermes for Reticulum — connect Hermes Agent to the Reticulum mesh network.

The supported architecture is the Hermes gateway platform adapter in
:mod:`hermes_reticulum.plugin`, loaded into the gateway process through the
``plugins/reticulum/`` shim. :mod:`hermes_reticulum.core` holds what the
adapter shares: access control and the tool-emoji table.

The retired standalone bridge is not in this tree. Its last version is
archived on branch ``archive/hermes-reticulum-bridge``, tag
``bridge-archive-v0.3.1``, and the ``hermes-reticulum`` console script is a
one-sentence shim that points there.
"""

__version__ = "0.4.0"
__author__ = "strtPath"
