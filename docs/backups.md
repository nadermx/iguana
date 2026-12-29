# Backups

Moved whole from CLAUDE.md on 2026-12-28.

`/usr/local/sbin/iguana-db-backup` (from `ansible/files/iguana-db-backup.sh`, `/etc/cron.d/iguana-backup`,
07:20 UTC nightly) dumps Postgres to `/var/backups/iguana/daily/`, **restores it into a scratch database and
checks nine key tables' row counts before pruning anything**, copies Sunday's dump to `weekly/` and tars
`backend/media` to `media/`. Kept 30 days / 26 weeks / 8 weeks. Any failure prunes nothing, logs
`journalctl -t iguana-backup` and emails `john@iguanacomedy.com`; `LAST_OK` holds the last verified run.
The `/chat/` agent's session files are tarred nightly into `agent/`. The dev box pulls the folder, and the uploads
(`/var/lib/iguana/{drop,comics,chat-files}`, into `files/`), at 03:40 local (`ansible/files/pull-iguana-backups.sh`, john's crontab) into
`~/backups/iguana/`, never with `--delete`, keeping 90 days; errors are `ERROR iguana_backup_pull` in its
`pull.log`. Restore: `gunzip -c <dump> | sudo -u postgres psql -d iguana` into an EMPTY database (the dump
is `--no-owner --no-acl`, so re-grant to `iguana` afterwards).
