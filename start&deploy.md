# QuizMaster Backend — Local Setup & Deployment Guide

This guide covers everything required to run the **QuizMaster Backend** locally for development and deploy it to a remote production server (e.g. AWS EC2 at **`13.51.204.184`**).

---

## 📋 Table of Contents
1. [Tech Stack Overview](#-tech-stack-overview)
2. [Environment Variables Reference](#-environment-variables-reference)
3. [Local Development Setup](#-local-development-setup)
   - [Method 1: Native Python (Virtual Environment)](#method-1-native-python-virtual-environment)
   - [Method 2: Local Docker Compose](#method-2-local-docker-compose)
4. [EC2 / Remote Server Deployment (`13.51.204.184`)](#-ec2--remote-server-deployment-1351204184)
   - [Step 1: Security Group & Firewall Setup](#step-1-security-group--firewall-setup)
   - [Step 2: Connect to the Server & Install Docker](#step-2-connect-to-the-server--install-docker)
   - [Step 3: Setup Project & Environment on Server](#step-3-setup-project--environment-on-server)
   - [Step 4: Launch via Docker Compose](#step-4-launch-via-docker-compose)
   - [Step 5: Setup Nginx Reverse Proxy (HTTP & WebSockets)](#step-5-setup-nginx-reverse-proxy-http--websockets)
   - [Step 6: (Optional) SSL Certificate with Let's Encrypt](#step-6-optional-ssl-certificate-with-lets-encrypt)
5. [Useful Management & Debugging Commands](#-useful-management--debugging-commands)
6. [API & WebSocket Quick Test Reference](#-api--websocket-quick-test-reference)
7. [Troubleshooting & Common Issues](#-troubleshooting--common-issues)

---

## 🛠 Tech Stack Overview

- **Framework:** Django 5.2 + Django REST Framework
- **ASGI Server:** Daphne (for HTTP & Django Channels WebSockets)
- **Database:** MongoDB (via PyMongo) & SQLite (for Django internal tables/auth sessions)
- **WebSocket Channel Layer:** Redis 7+
- **Authentication:** JWT (HttpOnly Cookie-based via SimpleJWT & PyMongo)
- **AI Service:** Google Gemini API (`google-generativeai`)
- **Containerization:** Docker & Docker Compose

---

## 🔑 Environment Variables Reference

Create a `.env` file in the root directory `QuizMaster-Backend/`.

### `.env` Structure:

```env
# 1. Django Security & Core Settings
SECRET_KEY=your-super-secret-django-key-here
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1,13.51.204.184

# 2. Database Connection (MongoDB Atlas or Local MongoDB)
MONGO_URI=mongodb+srv://<username>:<password>@cluster0.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0

# 3. Redis Channel Layer
# For Local Native Python: redis://127.0.0.1:6379/0
# For Docker Compose: redis://redis:6379/0
REDIS_URL=redis://127.0.0.1:6379/0

# 4. Cookie & Security Policy
# Local: COOKIE_SECURE=False, SAME_SITE=Lax
# Production (HTTPS): COOKIE_SECURE=True, SAME_SITE=None
COOKIE_SECURE=False
SAME_SITE=Lax

# 5. CORS Settings
CORS_ALLOW_ALL_ORIGINS=True
# Or specify allowed frontend domains (comma-separated):
# CORS_ALLOWED_ORIGINS=http://localhost:3000,http://13.51.204.184:3000

# 6. Google Gemini AI API Key
GEMINI_API_KEY=AIzaSyYourGeminiApiKeyHere

# 7. Production SSL Redirect (Set False if accessing via raw IP without SSL)
SECURE_SSL_REDIRECT=False
```

---

## 💻 Local Development Setup

### Method 1: Native Python (Virtual Environment)

#### 1. Prerequisites
- Python 3.11+ installed.
- Redis server installed and running locally on port `6379` (e.g. via WSL, Docker `docker run -d -p 6379:6379 redis:7-alpine`, or native Windows Redis).
- MongoDB connection URI (MongoDB Atlas or local MongoDB).

#### 2. Create and activate virtual environment
**Windows (PowerShell):**
```powershell
cd D:\code\all\Quiz-Project\QuizMaster-Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

#### 3. Install dependencies
```bash
pip install -r requirements.txt
```

#### 4. Configure `.env`
Ensure `.env` exists in `QuizMaster-Backend/` with:
```env
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
REDIS_URL=redis://127.0.0.1:6379/0
COOKIE_SECURE=False
SAME_SITE=Lax
CORS_ALLOW_ALL_ORIGINS=True
MONGO_URI=your_mongo_uri
SECRET_KEY=your_secret_key
GEMINI_API_KEY=your_gemini_key
```

#### 5. Apply SQLite migrations & run server
```bash
cd quizmaster
python manage.py migrate
daphne -b 0.0.0.0 -p 8000 quizmaster.asgi:application
```

The server is now live at `http://localhost:8000` with WebSocket support at `ws://localhost:8000/ws/quiz/<session_id>/`.

---

### Method 2: Local Docker Compose

With Docker Compose, both Redis and Django (Daphne) will run in containers automatically:

```bash
# Build and start all services in detached mode
docker-compose up --build -d

# View real-time logs
docker-compose logs -f web

# Stop all containers
docker-compose down
```

---

## 🚀 EC2 / Remote Server Deployment (`13.51.204.184`)

### Step 1: Security Group & Firewall Setup

In your **AWS EC2 Management Console** (or server firewall), ensure the Security Group for instance **`13.51.204.184`** has the following inbound rules:

| Type | Port | Protocol | Source | Purpose |
|---|---|---|---|---|
| **SSH** | `22` | TCP | `Your IP` or `0.0.0.0/0` | Remote Terminal Access |
| **HTTP** | `80` | TCP | `0.0.0.0/0` | Web Traffic (Nginx / Direct) |
| **HTTPS** | `443` | TCP | `0.0.0.0/0` | Secure SSL Web Traffic |
| **Custom TCP** | `8000` | TCP | `0.0.0.0/0` | Direct Daphne Backend (if not using Nginx) |

> [!IMPORTANT]
> In **MongoDB Atlas**, make sure your cluster's **Network Access / IP Access List** includes the EC2 IP `13.51.204.184/32` (or `0.0.0.0/0`).

---

### Step 2: Connect to the Server & Install Docker

SSH into your server:
```bash
ssh -i /path/to/your-key.pem ubuntu@13.51.204.184
```

Update packages and install Docker & Docker Compose:
```bash
sudo apt update && sudo apt upgrade -y

# Install Docker
sudo apt install -y docker.io docker-compose git

# Allow ubuntu user to run Docker without sudo
sudo usermod -aG docker $USER
newgrp docker
```

---

### Step 3: Setup Project & Environment on Server

```bash
# Clone the repository
git clone https://github.com/GirdharKumawat/QuizMaster-Backend.git
cd QuizMaster-Backend

# Create production .env file
nano .env
```

Paste the production configuration:
```env
SECRET_KEY=replace_with_a_secure_random_key_django_prod
DEBUG=False
ALLOWED_HOSTS=13.51.204.184,localhost,127.0.0.1,yourdomain.com

MONGO_URI=mongodb+srv://<username>:<password>@cluster0.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0
REDIS_URL=redis://redis:6379/0

# Set False if serving over HTTP IP (13.51.204.184). Set True if HTTPS domain is configured.
COOKIE_SECURE=False
SAME_SITE=Lax
SECURE_SSL_REDIRECT=False

CORS_ALLOW_ALL_ORIGINS=True
# Or specify: CORS_ALLOWED_ORIGINS=http://13.51.204.184:3000,https://myquizfrontend.com

GEMINI_API_KEY=AIzaSyYourGeminiApiKeyHere
```
*(Press `Ctrl + O`, `Enter` to save, and `Ctrl + X` to exit nano)*

---

### Step 4: Launch via Docker Compose

```bash
# Build images and run containers in background
docker-compose up --build -d

# Verify container status
docker-compose ps

# Monitor application logs
docker-compose logs -f web
```

Your API is now accessible directly at:
- **HTTP API:** `http://13.51.204.184:8000/api/...`
- **WebSocket:** `ws://13.51.204.184:8000/ws/quiz/<session_id>/`

---

### Step 5: Setup Nginx Reverse Proxy (HTTP & WebSockets)

Using Nginx as a reverse proxy allows running on standard port **80/443**, handles SSL termination, and properly manages WebSocket connection upgrades (`Upgrade`, `Connection`).

#### 1. Install Nginx
```bash
sudo apt install -y nginx
```

#### 2. Create Nginx Configuration
```bash
sudo nano /etc/nginx/sites-available/quizmaster
```

Paste the following configuration:

```nginx
server {
    listen 80;
    server_name 13.51.204.184; # Replace with your domain name if you have one

    client_max_body_size 20M;

    # Backend API & Admin
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Django Channels WebSocket Routing
    location /ws/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 86400; # Keep WS connections open
    }
}
```

#### 3. Enable site and restart Nginx
```bash
sudo ln -sf /etc/nginx/sites-available/quizmaster /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

Now you can access:
- **API:** `http://13.51.204.184/api/...`
- **WebSocket:** `ws://13.51.204.184/ws/quiz/<session_id>/`

---

### Step 6: (Optional) SSL Certificate with Let's Encrypt

If you point a domain (e.g. `api.quizmaster.com`) to `13.51.204.184`:

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d api.quizmaster.com
```
After SSL is active:
1. Update `.env`:
   - `COOKIE_SECURE=True`
   - `SAME_SITE=None`
   - `SECURE_SSL_REDIRECT=True`
2. Restart docker containers:
   ```bash
   docker-compose down && docker-compose up -d
   ```
3. WebSocket connections will use `wss://api.quizmaster.com/ws/quiz/<session_id>/`.

---

## ⚙ Useful Management & Debugging Commands

```bash
# --- Docker Operations ---
# View running containers
docker-compose ps

# View live backend logs
docker-compose logs -f web

# View live redis logs
docker-compose logs -f redis

# Restart backend after code changes
git pull
docker-compose down
docker-compose up -d --build

# Run Django commands inside container (e.g., migrations, createsuperuser)
docker-compose exec web python manage.py migrate
docker-compose exec web python manage.py createsuperuser

# --- Nginx Operations ---
sudo nginx -t                # Test config syntax
sudo systemctl status nginx  # Check Nginx status
sudo systemctl restart nginx # Restart Nginx
sudo tail -f /var/log/nginx/error.log  # View Nginx errors
```

---

## 📡 API & WebSocket Quick Test Reference

### 1. Test User Signup
```bash
curl -X POST http://13.51.204.184:8000/api/user/signup/ \
  -H "Content-Type: application/json" \
  -d '{"username": "testuser", "email": "test@example.com", "password": "Password123!"}'
```

### 2. Test User Login
```bash
curl -X POST http://13.51.204.184:8000/api/user/login/ \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com", "password": "Password123!"}' \
  -c cookies.txt
```

### 3. Test Authentication Check
```bash
curl -X GET http://13.51.204.184:8000/api/user/isauthenticated/ \
  -b cookies.txt
```

### 4. Test WebSocket Connection
Connect via WebSocket client (e.g., Postman / browser console / wscat):
```bash
# Install wscat globally if needed: npm install -g wscat
wscat -c ws://13.51.204.184:8000/ws/quiz/<session_id>/
```

---

## ❓ Troubleshooting & Common Issues

| Issue | Cause | Solution |
|---|---|---|
| `ServerSelectionTimeoutError` (MongoDB) | MongoDB Atlas IP whitelist blocking server IP | Add `13.51.204.184` or `0.0.0.0/0` to Network Access in MongoDB Atlas. |
| `DisallowedHost at /` | `ALLOWED_HOSTS` in `.env` doesn't include server IP/domain | Add `13.51.204.184` to `ALLOWED_HOSTS` in `.env` and restart container. |
| WebSocket connection fails (HTTP 400/502) | Nginx missing `Upgrade` headers or Redis container down | Verify Nginx `proxy_set_header Upgrade $http_upgrade;` and check `docker-compose logs redis`. |
| Cookies not persisting on frontend | `COOKIE_SECURE` set to `True` on plain HTTP, or mismatched `SAME_SITE` | For plain HTTP (IP address), set `COOKIE_SECURE=False` and `SAME_SITE=Lax`. Set to `True`/`None` only with HTTPS. |
| Port 8000 / 80 unreachable from browser | AWS Security Group inbound rule missing | Open TCP ports `80`, `443`, and `8000` in the EC2 instance Security Group. |
