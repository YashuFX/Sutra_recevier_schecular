# Creates the application logins on the first start of an empty data volume (RULES A7, R6.7).
# Sourced (not executed) by the official mysql entrypoint, which provides docker_process_sql;
# keep this file non-executable. Passwords are read from the secret files named by
# SRS_INIT_*_PASSWORD_FILE and are never in git, in an image layer or on a command line.
#
# P00 grants: the minimum the api and migrate need on the `srs` schema. Per-table grants that
# enforce write ownership (A7: planner and api write plan rows, rtcore writes execution rows)
# arrive in P06 together with the tables; this file is replaced by a migration then.
#
# ASSUMPTION: a password is 24-128 chars of [A-Za-z0-9._-], so it can sit inside an SQL string
# literal without escaping; anything else stops the database from starting (fails closed).

if ! declare -F docker_process_sql > /dev/null; then
    echo "01_users.sh must be sourced by the mysql entrypoint, not executed" >&2
    exit 1
fi

srs_password() {
    local file_var="$1" file password
    file="${!file_var:-}"
    if [ -z "$file" ] || [ ! -r "$file" ]; then
        mysql_error "$file_var must name a readable secret file"
    fi
    password="$(tr -d '\r\n' < "$file")"
    if ! [[ "$password" =~ ^[A-Za-z0-9._-]{24,128}$ ]]; then
        mysql_error "the secret in $file_var is not 24-128 characters of [A-Za-z0-9._-]"
    fi
    printf '%s' "$password"
}

srs_create_login() {
    local login="$1" password="$2" privileges="$3"
    docker_process_sql --database=mysql <<-SQL
		CREATE USER IF NOT EXISTS '${login}'@'%' IDENTIFIED BY '${password}';
		ALTER USER '${login}'@'%' IDENTIFIED BY '${password}';
		GRANT ${privileges} ON \`${MYSQL_DATABASE}\`.* TO '${login}'@'%';
	SQL
    mysql_note "login ${login} ready"
}

DML="SELECT, INSERT, UPDATE, DELETE"
srs_create_login srs_api "$(srs_password SRS_INIT_API_PASSWORD_FILE)" "$DML"
srs_create_login srs_planner "$(srs_password SRS_INIT_PLANNER_PASSWORD_FILE)" "$DML"
srs_create_login srs_rtcore "$(srs_password SRS_INIT_RTCORE_PASSWORD_FILE)" "$DML"
# The one login that may change the schema; only the one-shot `migrate` job uses it (R6.4).
srs_create_login srs_migrate "$(srs_password SRS_INIT_MIGRATE_PASSWORD_FILE)" "ALL PRIVILEGES"
