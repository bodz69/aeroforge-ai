# WO26b — Remember an operator hold
Only edit src/aeroforge/core/fc/gate.py. Add one typed instance field at the end of Gate.__init__: hold is bool, initially False. It is True while the operator, not a protective action, asked to hold. Preserve everything else.
## Acceptance
- tests/selfbuild/test_wo26b.py and lint pass.
