"""Shared parts of learned-evaluation campaigns.

A campaign is one constants module in `tools.learning.campaigns`. It names its
store, evidence prefix, approval and decision rules. These modules hold the
generic machinery: digest-bound objects, Batch jobs, opening reservation,
paired games, clocked blocks, the adaptive screen, the formal test and the
replay of stored decisions.
"""
