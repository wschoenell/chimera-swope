Galil DMC motion-controller client
==================================

Originally a standalone repo (`carnegie-observatories/galil`), merged into
chimera-swope as `chimera_swope.util.galil` on 2026-04-26. Pre-merge
history is preserved — `git log --follow chimera_swope/util/galil/galil.py`
shows the original commits.

Example usage
-------------

```python
from chimera_swope.util.galil.galil import Galil
g = Galil("10.8.80.120")
g.move_to_angle(0)
```