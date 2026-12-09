Failing fixtures live here, one per oracle row.

A fixture is a module with ``score(facts) -> str`` that returns an outcome
other than the row it proves. It is a copy of the scorer with one rule
reverted, kept next to the row it belongs to. Step 0 has no scorer rules and
no rows, so this directory is empty on purpose.
