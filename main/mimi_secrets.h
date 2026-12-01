/*
 * MimiClaw Build-time Secrets
 *
 * This is the ONLY way to configure MimiClaw.
 * Copy this file to mimi_secrets.h and fill in your values.
 * After any change, rebuild: idf.py fullclean && idf.py build
 *
 *   cp mimi_secrets.h.example mimi_secrets.h
 */

#pragma once

/* Backend Server IP */
/* BACKEND_IP is now automatically detected in CMakeLists.txt (same as HOST_IP) */

/* WiFi */
#define MIMI_SECRET_WIFI_SSID ""
#define MIMI_SECRET_WIFI_PASS ""

/* Telegram Bot */
#define MIMI_SECRET_TG_TOKEN "8677177292:AAEau-pZw1FKlpG17c0Ge5ZIPx5Uy2gszDs"    

/* Feishu Bot */
#define MIMI_SECRET_FEISHU_APP_ID ""
#define MIMI_SECRET_FEISHU_APP_SECRET ""

/* OpenAI API 
   jeff local :sk-lm-EYkOD1Zn:fciMcRotq2eyNmXbCxYV*/
#define MIMI_SECRET_API_KEY "sk-szCmqob9EQm3wsSkyiFylhdwqdZdt0jURHI307HDY7LiCv8F"
#define MIMI_SECRET_MODEL "agnes-3.0-flash"
#define MIMI_SECRET_MODEL_PROVIDER "openai"
#define MIMI_SECRET_OPENAI_URL "https://apihub.agnes-ai.com/v1/chat/completions"

/* HTTP Proxy (leave empty or set both) */
#define MIMI_SECRET_PROXY_HOST ""
#define MIMI_SECRET_PROXY_PORT ""
#define MIMI_SECRET_PROXY_TYPE "" /* "http" or "socks5" */

/* Brave Search API */
#define MIMI_SECRET_SEARCH_KEY ""
/* Tavily Search API */
#define MIMI_SECRET_TAVILY_KEY ""
