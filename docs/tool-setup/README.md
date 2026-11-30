# Tool Setup Guides

Configuration guides for MimiClaw's external service integrations.

Related local setup guide:

- [Wi-Fi AP Onboarding Guide](../WIFI_ONBOARDING_AP.md) — configure firmware builds that expose the local `MimiClaw-XXXX` onboarding/admin access point

## Guides

| Guide | Service | Description |
|-------|---------|-------------|
| [Tavily Setup](TAVILY_SETUP.md) | [Tavily](https://tavily.com) | Web search API — preferred search provider for the `web_search` tool |

## Overview

MimiClaw integrates with external services to extend its capabilities. Each guide below walks through obtaining API credentials, configuring runtime NVS settings via the Serial CLI, and verifying the integration.

All device-side tool keys are persisted in NVS flash via serial CLI commands (no firmware rebuild needed).
