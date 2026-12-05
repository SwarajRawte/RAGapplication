# Duplicate record investigation
Unique-constraint failures can result from duplicate identifiers or a retry after an earlier successful write. Trace the identifier and request history before changing a database constraint.

Confirm whether the existing record is valid and whether the write operation is idempotent.
