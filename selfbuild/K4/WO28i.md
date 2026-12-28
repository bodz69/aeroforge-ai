# WO28i — Give the controller a parameter set
Only edit src/aeroforge/core/fc/controller.py. Controller.__init__ gets one more parameter at the end: params: dict[str, Any] | None = None
Right after self.state = Memory() add: if params is not None: self.state.params = dict(params)
Without it the controller keeps the default parameters. Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28i.py and lint pass.
