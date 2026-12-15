DROP TABLE aero_requests;
DROP INDEX learning_skill_finished;
DROP INDEX learning_skill_family;
ALTER TABLE aero_status DROP COLUMN request_id;
ALTER TABLE aero_status DROP COLUMN skill;
ALTER TABLE uav_lesson_meta DROP COLUMN skill;
ALTER TABLE eval_runs DROP COLUMN skill;
ALTER TABLE learning_episodes DROP COLUMN skill;
