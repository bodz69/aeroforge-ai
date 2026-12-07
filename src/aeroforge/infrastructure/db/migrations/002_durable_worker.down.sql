DROP TABLE task_effects;
DROP INDEX tasks_state_lease;
DROP INDEX tasks_state_available;
ALTER TABLE tasks DROP COLUMN cancel_requested;
ALTER TABLE tasks DROP COLUMN last_error;
ALTER TABLE tasks DROP COLUMN max_attempts;
ALTER TABLE tasks DROP COLUMN available_at;
