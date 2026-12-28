# Running it for other people

`docker-compose.prod.yml` is a separate stack with its own name, data and secrets. It can run next to the development
stack. Only the web server is reachable, and only from the same computer until you decide otherwise.

## First start

```powershell
./dev.ps1 prod up                                    # makes .env.prod with random secrets, builds, starts, waits
./dev.ps1 prod user someone@example.com --name "Name" # asks for a password
```

Open <http://127.0.0.1:8080>. Nobody can sign up by themselves; make each account with the second command. The same
command gives an existing account a new password.

On Linux: `make prod-up`, then `make prod-user EMAIL=someone@example.com`.

**Keep a copy of `.env.prod` somewhere safe.** The database only accepts the password it was first started with.

## HTTPS

Do not let people log in over plain HTTP: passwords could be read on the way. Put a server that does HTTPS in front.
With [Caddy](https://caddyserver.com) this is the whole configuration, and it fetches the certificate by itself:

```
exterior.example.com {
    reverse_proxy 127.0.0.1:8080
}
```

Then set `TRUSTED_PROXY=172.16.0.0/12` in `.env.prod` and run `./dev.ps1 prod up` again, so that sign-in limits count
each visitor and not Caddy. Do this only when the site cannot also be reached directly.

## Backup and restore

```powershell
./dev.ps1 prod backup D:\backups     # on Linux: deployment/infrastructure/backup.sh /srv/backups
```

This copies the database and all files while the app keeps running, and checks that both copies can be read. Run it
daily from Task Scheduler or cron, and keep copies on another machine.

To restore into an empty installation (in Bash; `B` is the backup folder):

```bash
P="docker compose -f docker-compose.prod.yml --env-file .env.prod"
$P up -d --wait db
$P exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner --exit-on-error' < "$B/database.dump"
$P create storage
docker run --rm -i -v aiea-prod_storage-data:/data --entrypoint tar chrislusf/seaweedfs:4.59 -C /data -xf - < "$B/files.tar"
$P up -d --wait
```

## Update

Make a backup, get the new code, then run `./dev.ps1 prod up`. Database changes are applied before the new version
starts. Jobs that were running continue afterwards.

## Monitoring

```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod --profile monitoring up -d
```

Prometheus is then at <http://127.0.0.1:9090> with four alerts: the API is down, server errors, jobs waiting, and jobs
failing. They are only shown there until you connect an Alertmanager. Logs are one JSON object per line:
`./dev.ps1 prod logs api`. An error message shown to a user has a reference that is also in the log.

## Size

Everything runs on one computer. Reading, designing and exporting take seconds; rendering uses every core. If renders
wait too long, `worker-blender` can in principle run on a stronger machine that reaches Redis and the storage. That has
not been tried.

## Before you open it to the internet

- [ ] HTTPS works, and `WEB_ADDRESS` is still bound to 127.0.0.1 or a private address
- [ ] `ALLOW_REGISTRATION=false`
- [ ] A backup was made **and restored** once
- [ ] The licences of PyMuPDF and Blender are settled: see [Licences](../ARCHITECTURE.md#licences)
- [ ] Uploads are scanned for viruses if strangers can upload. The app does not do this
