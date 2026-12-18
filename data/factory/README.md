# The stack of the factory

Every first version starts with the numbered files of this folder, in the
order of their names. They are the part of the context that never changes
between two builds, so the provider bills them at the cache price.

Rules of the stack:

1. From what never changes to what always changes: rules, then lessons, then
   the request, then each step.
2. Nothing here may depend on the visitor, the date or a counter. One changed
   byte is paid again from that byte to the end.
3. Append. A lesson goes in a new file with a higher number, never in the
   middle of an old one.
4. A lesson enters after a person reviewed it. `python -m rb.sponsor specs DIR`
   writes the drafts that come from real builds.
