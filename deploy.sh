#!/bin/bash
set -euo pipefail

# Configuration
SERVER_USER="temp"
SERVER_HOST="thompson.uz"
SERVER_PORT="1089"
REMOTE_PATH="~/HW_Chechker_bot"

# Function to show status
show_status() {
    local message="$1"
    local type="$2"
    if [ "$type" = "info" ]; then
        echo -e "\033[36m🔵 $message\033[0m" # Cyan
    elif [ "$type" = "success" ]; then
        echo -e "\033[32m✅ $message\033[0m" # Green
    elif [ "$type" = "error" ]; then
        echo -e "\033[31m❌ $message\033[0m" # Red
    fi
}

echo -e "\n\033[33m🚀 Starting deployment to $SERVER_HOST (port $SERVER_PORT)...\033[0m\n"

# 1. Syncing code
show_status "Syncing code to server..." "info"
# В scp порт указывается через заглавную -P
if ! scp -P "$SERVER_PORT" -r \
    bot.py config.py prompts services handlers middlewares storage utils \
    Dockerfile docker-compose.yml requirements.txt .env.example \
    "${SERVER_USER}@${SERVER_HOST}:${REMOTE_PATH}/"; then
    show_status "Error syncing code" "error"
    exit 1
fi
show_status "Code synced successfully." "success"

# 2. Restarting container on server
show_status "Restarting Docker containers on server..." "info"
commands="cd $REMOTE_PATH && if docker compose version >/dev/null 2>&1; then docker compose down && docker compose up -d --build; else docker-compose down && docker-compose up -d --build; fi"
# В ssh порт указывается через строчную -p
if ! ssh -p "$SERVER_PORT" "${SERVER_USER}@${SERVER_HOST}" "$commands"; then
    show_status "Error restarting containers" "error"
    exit 1
fi
show_status "Containers restarted and updated successfully!" "success"

echo -e "\n\033[35m🎉 Deployment completed successfully!\033[0m\n"
