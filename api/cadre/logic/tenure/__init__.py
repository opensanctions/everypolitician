"""Tenures: reading, writing, merging and deleting them by record key.

A tenure names its person and position by records, resolved through the record table
on every read, so a merge that moves the records moves the tenure with no update.
"""
