CREATE UNIQUE INDEX aero_one_mission ON aero_requests(skill)
    WHERE skill = 'mission' AND status = 'RUNNING';
CREATE INDEX aero_mission_history ON aero_requests(created_at DESC)
    WHERE skill = 'mission';
