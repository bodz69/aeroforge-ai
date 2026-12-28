# WO28t — Length of a protective hold
Only edit src/aeroforge/core/fc/guidance.py. In the line with elapsed < 6.0 the fixed number 6.0 becomes g.params.get("FS_HOLD_S", 6.0). Everything else stays.
## Acceptance
- tests/selfbuild/test_wo28t.py and lint pass.
