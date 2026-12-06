#!/bin/bash
# Deep Freeze for the demo site (server side of coptic_sunday_school/demo.py). Lives on the server as /opt/sundaysc-demo/freeze.sh.
#   freeze.sh            loop: when the demo account was used (marker file) and nobody is in any more, restore the pristine dump
#   freeze.sh snapshot   take a new pristine dump of the demo database (after changing the made-up data)
#   freeze.sh reset      restore the pristine dump now
set -u
cd /opt/sundaysc-demo
S=demo.example.com
V=/var/lib/docker/volumes/sundaysc-demo_sites/_data/$S
MARK=$V/private/demo_dirty
PRISTINE=$V/private/pristine
B="docker compose exec -T backend bench --site $S"
DB=$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['db_name'])" "$V/site_config.json")

# The pristine copy is DATA ONLY (no CREATE/DROP TABLE): DDL is very slow under gVisor (minutes), plain DELETE + INSERT in
# one transaction takes seconds. After a migrate (schema change) take a new snapshot.
sql() { docker compose exec -T -e MYSQL_PWD="$(cat secrets/db_root_password)" db "$@"; }

reset() {
	echo "$(date +%T) restoring pristine data"
	{
		echo "SET FOREIGN_KEY_CHECKS=0; SET UNIQUE_CHECKS=0; SET autocommit=0;"
		sql mariadb -uroot -N -e "select concat('DELETE FROM \`',table_name,'\`;') from information_schema.tables where table_schema='$DB' and table_type='BASE TABLE'" </dev/null
		zcat "$PRISTINE/data.sql.gz"
		echo "COMMIT;"
	} | sql mariadb -uroot "$DB" >/tmp/demo-restore.log 2>&1 \
		|| { echo "restore FAILED, see /tmp/demo-restore.log"; return 1; }
	rm -f "$MARK"
	docker compose exec -T redis-cache sh -c 'redis-cli -a "$REDIS_PASSWORD" flushall' </dev/null >/dev/null 2>&1
	echo "$(date +%T) done"
}

case "${1:-loop}" in
	snapshot)
		mkdir -p "$PRISTINE"; rm -f "$MARK"
		sql mariadb-dump -uroot --no-create-info --skip-triggers --single-transaction --skip-comments "$DB" </dev/null | gzip > "$PRISTINE/data.sql.gz"
		chmod -R a+rX "$PRISTINE"; ls -l "$PRISTINE" ;;
	reset) reset ;;
	loop)
		while true; do
			if [ -e "$MARK" ] && [ -s "$PRISTINE/data.sql.gz" ]; then
				[ "$($B execute coptic_sunday_school.demo.idle </dev/null 2>/dev/null | tail -1)" = IDLE ] && reset
			fi
			sleep 5
		done ;;
esac
