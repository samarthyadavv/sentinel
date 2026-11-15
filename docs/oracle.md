# Oracle Cloud VM deployment

This configuration runs Sentinel's web/API, background worker, PostgreSQL/pgvector, Redis, and Caddy HTTPS on one VM. It does not provision Oracle infrastructure or claim a live deployment.

## 1. Create the VM in your Oracle console

Use Compute → Instances → Create instance in your tenancy's home region. Select an Ubuntu LTS image and a shape explicitly marked **Always Free eligible** in your console. Ampere A1 ARM is suitable if available; select approximately 2 OCPUs and 12 GB RAM only if the console confirms that allocation fits your remaining free allowance. Availability and eligibility vary: do not substitute a paid shape to work around exhausted capacity. A tiny 1 GB VM is not a good fit for this complete stack and its build.

Select a public subnet with an internet gateway and a public IPv4 address. Generate/select an SSH key, retaining its private half securely. Check boot-volume allocation against your remaining free storage allowance. Review the estimated charges before creation; this guide does not guarantee a zero bill.

Network security group/security-list ingress:

- TCP 22 only from your own public IP (`your-ip/32`).
- TCP 80 and 443 for website visitors.
- Do not expose 8000, 5432, or 6379.

Ubuntu's OS firewall must also allow 22/80/443. Check the image's existing rules before changing anything; preserve SSH access and Oracle's image-specific rules. Configure outbound DNS/HTTPS and ACME reachability. Do not flush the firewall or disable it globally.

## 2. Prepare access, DNS, and identity

Connect as the image's SSH user (normally `ubuntu`), using the private key stored on your computer. Verify the host-key fingerprint through a trusted console source; never disable host-key checking.

Point a domain you control (or a free DNS subdomain) to the VM public IP with an A record. Remove stale AAAA records unless IPv6 is actually configured. The domain must resolve correctly before automatic HTTPS works.

Create an OIDC web application with a provider you control, require verified email, and register `https://YOUR_DOMAIN/api/auth/callback`. Credentials are entered on the VM; do not send them through chat or commit them. This project does not create an identity provider automatically.

## 3. Install Docker and copy the source

Install Docker Engine and the Compose plugin using Docker's official Ubuntu instructions:
https://docs.docker.com/engine/install/ubuntu/

Use a normal account with controlled sudo access. Docker group membership is effectively root access; do not grant it to untrusted users.

The GitHub repository may be private. Authenticate cloning through a secure mechanism available on the VM, or transfer a clean archive from an authenticated local checkout. Never embed a token in the Git URL. From your local checkout:

```bash
git archive --format=tar HEAD | ssh ubuntu@YOUR_VM_IP 'mkdir -p ~/sentinel && tar -xf - -C ~/sentinel'
```

This transfers tracked source only, excluding environment secrets and local caches. Run subsequent commands on the VM:

```bash
cd ~/sentinel
python3 scripts/configure-production.py --domain YOUR_DOMAIN
# Enter OIDC configuration when prompted; secrets are hidden.
docker compose --env-file .env.production -f compose.production.yaml config --quiet
docker compose --env-file .env.production -f compose.production.yaml build web
docker compose --env-file .env.production -f compose.production.yaml up -d --wait
```

Use `sudo docker` if your Docker installation requires it. The build creates one non-root application image shared by web, worker, and migration. Migration runs after PostgreSQL readiness; the API waits for successful migration. Caddy serves HTTPS on 443 and redirects HTTP. The API, PostgreSQL, and Redis have no published host ports. Persistent named volumes retain database, queue, and TLS state.

The environment helper uses fresh random database/session secrets, refuses to overwrite an existing configuration, and starts in mock AI mode. Do not rerun it to rotate the password for an existing PostgreSQL volume: changing an environment variable alone does not change the database's stored password.

## 4. Verify before sharing

```bash
curl --fail https://YOUR_DOMAIN/health
curl --fail https://YOUR_DOMAIN/ready
docker compose --env-file .env.production -f compose.production.yaml ps
```

Sign in, create two workspaces, upload a document, wait for processing, ask a question, inspect a citation, revoke an API key, and delete the document. Verify the second workspace cannot retrieve the first workspace's document. Confirm worker activity using restricted operational access. The mock provider is clearly labeled and incurs no external model requests.

To enable real AI, securely edit `.env.production`, configure `AI_MODE=openai`, `OPENAI_API_KEY`, and model names, then recreate web and worker. Do not switch embedding mode on existing documents without re-ingesting them. Set provider spending caps; chat-token limits exclude embeddings.

## Operations

- Keep Ubuntu and Docker patched; keep a recovery path through the Oracle console.
- Back up PostgreSQL outside the VM and test restores. Named volumes are persistence, not backups.
- Do not run `docker compose down -v`: it deletes the data volumes.
- Treat `.env.production` and database backups as secrets.
- Before an update, take a backup, transfer/review the new source, rebuild web, and rerun `up -d --wait`. Avoid concurrent deploys/migrations.
- Check the threat model and runbook. PDF parsing is not sandboxed, and the upload/queue publication gap still needs operational recovery if a process crashes.

## Current access blocker

The implementation session has no Oracle CLI, OCI credentials, VM address, or SSH credential configured. Creating the account/VM and securely arranging access is required before an agent can execute this deployment. No live Oracle URL is claimed.
