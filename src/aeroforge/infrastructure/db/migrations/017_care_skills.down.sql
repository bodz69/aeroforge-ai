DELETE FROM aero_skill_events WHERE actor = 'MU19'
    AND skill_name IN ('prearm', 'param_audit', 'param_setup', 'log_review')
    AND json_extract(evidence_json, '$.bank') = 'care1';
