-- Backfill the published care1 history, including on fresh simulation databases.
-- Dates in evidence refer to the gate. created_at records when this database was migrated.
WITH results(skill, first, final) AS (
    VALUES ('prearm',44,44), ('param_audit',46,47), ('param_setup',48,48), ('log_review',48,48)
), steps(seq, previous, status, reason) AS (
    VALUES (1,'DRAFT','VALIDATED','Seven checks required by the registered care1 freeze'),
           (2,'VALIDATED','BASELINED','Published valid care1 baseline, three repeats, no rerun'),
           (3,'BASELINED','ACTIVE','MU19 simulation requests with one repair and independent admission')
)
INSERT INTO aero_skill_events(skill_name,from_status,to_status,actor,reason,evidence_json,created_at)
SELECT skill, previous, status, 'MU19', reason,
       json_object('protocol','docs/protocols/care_gate_v1.md','date','2026-12-31','bank','care1',
                   'manifest','care1/MANIFEST.json','validation','care1/' || skill || '/VALIDATION.json',
                   'report','care_gate.json','rows',48,'first',first,'final',final,
                   'stops_first',0,'stops_final',0,'profile','precise_qwen35','format','v3'),
       strftime('%Y-%m-%dT%H:%M:%fZ','now')
FROM results CROSS JOIN steps
WHERE NOT EXISTS (
    SELECT 1 FROM aero_skill_events e WHERE e.skill_name = skill AND e.to_status = steps.status
)
ORDER BY seq, skill;
