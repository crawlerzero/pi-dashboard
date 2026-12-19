"""Collectors: framework-agnostic readers of /proc, /sys and statvfs.

Collectors perform no rendering and no I/O beyond reading kernel
interfaces; each returns a plain dict merged into the frame data.
Stateful collectors (CPU, network) keep previous samples to compute
deltas.
"""
