Henrietta Python library
========================

Originally a standalone repo (`carnegie-observatories/henrietta-python`),
merged into chimera-swope as `chimera_swope.util.henrietta` on 2026-04-26.
Pre-merge history is preserved — `git log --follow chimera_swope/util/henrietta/henrietta.py`
shows the original commits.

Usage example:

```python
from chimera_swope.util.henrietta.henrietta import Henrietta
h = Henrietta("10.8.80.126")
h.open()
h.move_diffuser(0)
```