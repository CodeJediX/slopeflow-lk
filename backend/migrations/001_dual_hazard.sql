CREATE TABLE IF NOT EXISTS pilot_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS officer_google_flows (
    state_hash TEXT PRIMARY KEY,
    nonce TEXT NOT NULL,
    verifier TEXT NOT NULL,
    reports INTEGER NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS officer_google_sessions (
    session_hash TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    subject TEXT NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS officer_google_identities (
    email TEXT PRIMARY KEY,
    subject TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sensor_nodes (
    device_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    hazard_type TEXT NOT NULL CHECK(hazard_type IN ('FLOOD', 'LANDSLIDE')),
    district TEXT NOT NULL,
    town TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    sim_status TEXT NOT NULL DEFAULT 'OFFLINE',
    last_heartbeat REAL,
    risk_state TEXT NOT NULL DEFAULT 'NORMAL',
    scenario TEXT,
    simulated INTEGER NOT NULL,
    rules TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS telemetry_logs (
    id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES sensor_nodes(device_id),
    event_id TEXT NOT NULL,
    recorded_at REAL NOT NULL,
    simulated INTEGER NOT NULL,
    risk_state TEXT NOT NULL,
    water_level_cm REAL,
    threshold_pct REAL,
    secondary_sensor_triggered INTEGER,
    camera_snapshot_url TEXT,
    axis_x REAL,
    axis_y REAL,
    axis_z REAL,
    tilt_delta_deg REAL,
    soil_moisture_pct REAL,
    UNIQUE(device_id, event_id)
);
CREATE INDEX IF NOT EXISTS telemetry_device ON telemetry_logs(device_id, id DESC);
CREATE TABLE IF NOT EXISTS citizens (
    user_id TEXT PRIMARY KEY,
    secret_hash TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    district TEXT NOT NULL,
    town TEXT NOT NULL,
    push_token TEXT,
    location_revision INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS citizen_push_token ON citizens(push_token) WHERE push_token IS NOT NULL;
CREATE INDEX IF NOT EXISTS citizen_target ON citizens(district, town);
CREATE TABLE IF NOT EXISTS warnings (
    warning_id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES sensor_nodes(device_id),
    created_at REAL NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('ACTIVE', 'DISPATCHED', 'CLOSED'))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_warning ON warnings(device_id) WHERE status = 'ACTIVE';
CREATE TABLE IF NOT EXISTS alerts (
    alert_id INTEGER PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES sensor_nodes(device_id),
    warning_id INTEGER UNIQUE REFERENCES warnings(warning_id),
    hazard_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('MODERATE', 'CRITICAL')),
    dispatch_mode TEXT NOT NULL CHECK(dispatch_mode IN ('MANUAL_HOST', 'AUTO_AGENT')),
    district TEXT NOT NULL,
    town TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at REAL NOT NULL,
    simulated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS alert_recipients (
    alert_id INTEGER NOT NULL REFERENCES alerts(alert_id),
    user_id TEXT NOT NULL REFERENCES citizens(user_id),
    location_revision INTEGER NOT NULL,
    push_state TEXT NOT NULL DEFAULT 'PENDING',
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at REAL NOT NULL DEFAULT 0,
    PRIMARY KEY(alert_id, user_id)
);
CREATE TABLE IF NOT EXISTS manual_town_alerts (
    event_id TEXT PRIMARY KEY,
    alert_id INTEGER NOT NULL UNIQUE REFERENCES alerts(alert_id),
    kind TEXT NOT NULL CHECK (kind IN ('custom', 'evacuation')),
    authority_reference TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS recipient_inbox ON alert_recipients(user_id, location_revision, alert_id);
CREATE INDEX IF NOT EXISTS recipient_worker ON alert_recipients(push_state, retry_at);
