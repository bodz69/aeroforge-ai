CREATE TABLE sim_leases (
    resource TEXT PRIMARY KEY NOT NULL,
    owner TEXT NOT NULL,
    container_name TEXT NOT NULL,
    lease_until REAL NOT NULL,
    fencing_token INTEGER NOT NULL CHECK (fencing_token > 0)
);
