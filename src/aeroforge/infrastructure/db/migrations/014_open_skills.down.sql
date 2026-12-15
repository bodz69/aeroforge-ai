DROP TABLE aero_skill_events;
DROP TABLE aero_skill_proposals;
DROP INDEX aero_request_suggested_skill;
ALTER TABLE aero_requests DROP COLUMN suggested_skill;
ALTER TABLE aero_requests DROP COLUMN verdict;
ALTER TABLE aero_requests DROP COLUMN route_reason;
ALTER TABLE aero_requests DROP COLUMN routed_skill;
