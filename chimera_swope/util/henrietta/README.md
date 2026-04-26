Henrietta Python library
========================

Installation

```bash
git clone https://github.com/carnegie-observatories/henrietta-python.git
cd henrietta-python
uv venv

 
Usage example:

```python
from henrietta.henrietta import Henrietta
h = Henrietta("10.8.80.126")
h.open()
h.move_diffuser(0)
```