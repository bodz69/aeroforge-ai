# WO28a — The controller remembers its parameters
Only edit src/aeroforge/core/fc/memory.py. Add two imports below the existing future import:
from typing import Any
from aeroforge.core.params import default_params
In Memory.__init__ add one more attribute at the end: self.params: dict[str, Any] = default_params()
Add one line for it to the list of attributes in the class docstring: params: Parameters of the core by name. Change nothing else.
## Acceptance
- tests/selfbuild/test_wo28a.py and lint pass.
