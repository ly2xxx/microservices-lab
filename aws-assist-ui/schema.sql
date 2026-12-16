-- The AWS assist tutor's history (docs/aws-assist-tutor.md): learners, their conversations, the tutor's answers and
-- quiz progress, in the database aws_assist (aws-assist-ui/deploy/db.sh). Applied by store.PostgresStore at start;
-- every statement is idempotent. Row-level security keeps each learner to their own rows: the app sets
-- app.learner_id (or app.admin = 'on') with set_config(..., true) at the start of every transaction. FORCE applies
-- the policies to the tables' owner too, which is the role the app connects as. NULLIF: the admin's transactions set
-- app.learner_id to '' and ''::int is an error, even beside a true OR.

CREATE TABLE IF NOT EXISTS learners (
    id serial PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (name ~ '^[a-z][a-z0-9-]{1,31}$'),
    token_sha256 text NOT NULL,
    disabled boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    mode text NOT NULL CHECK (mode IN ('learn','quiz','compare','explain')),
    title text NOT NULL,
    node_id text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id bigserial PRIMARY KEY,
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    question text NOT NULL,
    answer jsonb NOT NULL,
    schema_version integer NOT NULL,
    model text NOT NULL,
    prompt_tokens integer NOT NULL DEFAULT 0,
    completion_tokens integer NOT NULL DEFAULT 0,
    latency_ms integer NOT NULL DEFAULT 0,
    quiz_choice text,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS progress (
    learner_id integer NOT NULL REFERENCES learners(id) ON DELETE CASCADE,
    domain text NOT NULL,
    service text NOT NULL,
    quiz_correct integer NOT NULL DEFAULT 0,
    quiz_total integer NOT NULL DEFAULT 0,
    last_seen timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (learner_id, domain, service)
);

ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS learner_rows ON conversations;
CREATE POLICY learner_rows ON conversations
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');

ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS learner_rows ON messages;
CREATE POLICY learner_rows ON messages
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');

ALTER TABLE progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE progress FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS learner_rows ON progress;
CREATE POLICY learner_rows ON progress
    USING (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on')
    WITH CHECK (learner_id = NULLIF(current_setting('app.learner_id', true), '')::int OR current_setting('app.admin', true) = 'on');

-- Login sessions (docs/aws-assist-accounts.md, piece 3): the cookie's token, stored only as SHA-256. Reached only in
-- the app's admin transactions, so no row-level security; a disabled learner's or reset token's sessions are deleted.
CREATE TABLE IF NOT EXISTS sessions (
    token_sha256 text PRIMARY KEY,
    learner_id integer REFERENCES learners(id) ON DELETE CASCADE,
    admin boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CHECK (admin OR learner_id IS NOT NULL)
);

ALTER TABLE learners ADD COLUMN IF NOT EXISTS role text NOT NULL DEFAULT 'learner' CHECK (role IN ('learner','admin'));
-- Sessions started with the machine credential (no account) end: only accounts start page sessions.
DELETE FROM sessions WHERE learner_id IS NULL;
