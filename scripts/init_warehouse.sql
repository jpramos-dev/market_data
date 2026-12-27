-- Suppress query output to avoid exposing generated SQL.
\o /dev/null

-- Create the Streamlit read-only role if it does not exist.
SELECT format(
    'CREATE ROLE streamlit_reader LOGIN PASSWORD %L',
    :'streamlit_password'
)
WHERE NOT EXISTS (
    SELECT 1
    FROM pg_roles
    WHERE rolname = 'streamlit_reader'
);
\gexec

-- Keep the role password synchronized with the environment.
SELECT format(
    'ALTER ROLE streamlit_reader WITH LOGIN PASSWORD %L',
    :'streamlit_password'
);
\gexec

-- Grant access to the database and existing objects.
GRANT CONNECT ON DATABASE :"database_name" TO streamlit_reader;
GRANT USAGE ON SCHEMA public TO streamlit_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO streamlit_reader;

-- Grant SELECT automatically on future tables created by the current role.
ALTER DEFAULT PRIVILEGES IN SCHEMA public
GRANT SELECT ON TABLES TO streamlit_reader;

-- Restore standard output.
\o