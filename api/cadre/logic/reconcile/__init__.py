"""The reconcile index: what a candidate lookup searches, and the lookup itself.

Each resource has an index table of its own, and one recipe ranks them all. A row holds the words of its resource, each once under the weight of the
strongest place it was found: a name, another name, a record key or a neighbour's
label. A query's words count by how rare they are among the resource's rows, so that
in "Mayor of Laon" it is "Laon" that decides. The resources differ only in where their
words come from.

A resource's write refreshes its own row; the `reprocess` sweep refreshes rows whose
resource or neighbours changed since they were indexed, and recounts the words. Text
is folded here, the same way on both sides, so Postgres only ever sees lower-case
ASCII words.
"""
