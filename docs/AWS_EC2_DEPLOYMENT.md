# AWS EC2 Production Deployment Guide — Enterprise Intelligence Agent (EIA)

> **Status:** Deployment configuration and documentation are prepared; no live AWS EC2 deployment has been executed in this workspace. Complete the steps below on your own AWS account.

## 1. EC2 Instance Preparation

- Launch an **Ubuntu Server 22.04 or 24.04 LTS** instance.
- Recommended size: **`t3.medium`** (2 vCPU, 4 GB RAM) minimum — `sentence-transformers` (`all-MiniLM-L6-v2`) and ChromaDB comfortably fit in 4 GB RAM; **`t3.large`** (8 GB RAM) is recommended for concurrent users.
- Storage: **30 GB gp3 EBS** root volume to accommodate Docker images, Hugging Face model cache, ChromaDB vectors, and uploaded documents.
- Attach an Elastic IP or point a DNS `A` record (e.g., `eia.yourdomain.com`) to the instance public IP.

## 2. Security Group Configuration

Configure inbound rules conservatively:

| Protocol | Port | Source | Purpose |
|---|---|---|---|
| SSH | 22 | Your static IP only | Server administration |
| HTTP | 80 | `0.0.0.0/0` | Web UI + ACME/Certbot challenge (redirect to HTTPS) |
| HTTPS | 443 | `0.0.0.0/0` | TLS-encrypted web app & SSE API |

Do **not** expose port `8000` publicly in production — Nginx proxies `/api/` internally to `backend:8000`.

## 3. Install Docker & Docker Compose Plugin

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg git
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
newgrp docker
docker --version && docker compose version
```

## 4. Clone Repository & Configure Environment

```bash
git clone <YOUR_REPO_URL> eia
cd eia
cp .env.example .env
nano .env
```

Set at minimum:
- `APP_ENV=production`
- `LLM_PROVIDER=gemini` (or `openai`)
- `GEMINI_API_KEY=<your-key>` (or `OPENAI_API_KEY=<your-key>`)
- `SEARCH_PROVIDER=duckduckgo` (or `tavily` + `TAVILY_API_KEY=<your-key>`)
- `ALLOWED_ORIGINS=https://eia.yourdomain.com`

Ensure `.env` has restrictive permissions:
```bash
chmod 600 .env
```

## 5. Build & Launch Containers

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f backend
```

## 6. Host Reverse Proxy (Nginx) & HTTPS (Certbot)

The frontend container already includes Nginx serving the React SPA and proxying `/api/` with SSE buffering disabled. For HTTPS termination on the host:

1. Change the frontend port mapping in `docker-compose.yml` to `"127.0.0.1:8080:80"` and remove the public `"8000:8000"` binding.
2. Install host Nginx & Certbot:
   ```bash
   sudo apt-get install -y nginx certbot python3-certbot-nginx
   ```
3. Create `/etc/nginx/sites-available/eia`:
   ```nginx
   server {
       server_name eia.yourdomain.com;

       client_max_body_size 25M;

       location / {
           proxy_pass http://127.0.0.1:8080;
           proxy_http_version 1.1;
           proxy_set_header Host $host;
           proxy_set_header X-Real-IP $remote_addr;
           proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
           proxy_set_header X-Forwarded-Proto $scheme;
           proxy_buffering off;
           proxy_cache off;
           proxy_read_timeout 360s;
       }
   }
   ```
4. Enable site and issue Let's Encrypt TLS certificate:
   ```bash
   sudo ln -s /etc/nginx/sites-available/eia /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   sudo certbot --nginx -d eia.yourdomain.com
   ```

## 7. API Health Verification

```bash
curl -fsS https://eia.yourdomain.com/api/health | jq .
```

Confirm:
- `"status": "healthy"`
- `"llm_configured": true`
- `"vector_store_provider": "chromadb"`

## 8. Persistent Storage & Backups

Named Docker volumes survive container rebuilds and restarts:
- `eia_data`: SQLite databases (`app_state.db`, `enterprise_data.db`), ChromaDB persistent index (`/app/data/chroma`), uploaded documents, and evaluation reports.
- `eia_hf_cache`: Cached Sentence Transformers model weights.

Back up `eia_data` periodically:
```bash
docker run --rm -v eia_eia_data:/data -v $(pwd)/backups:/backup alpine \
  tar czf /backup/eia_data_$(date +%F).tar.gz -C /data .
```

## 9. Troubleshooting

| Issue | Check | Fix |
|---|---|---|
| SSE stream stalls after 60s | Nginx buffering/timeout | Ensure `proxy_buffering off;` and `proxy_read_timeout 360s;` |
| First document upload is slow | Model download | First call downloads `all-MiniLM-L6-v2` (~90 MB) into `eia_hf_cache` |
| `503 LLM API key missing` | `.env` configuration | Set `GEMINI_API_KEY` or `OPENAI_API_KEY` and run `docker compose restart backend` |
| Container OOM killed | RAM usage | Upgrade EC2 to `t3.medium`/`t3.large` or add 2 GB swap |
| Upload rejected `400` | File guardrails | Only `.pdf`, `.md`, `.html`/`.htm` up to `MAX_UPLOAD_MB` (default 20 MB) allowed |
