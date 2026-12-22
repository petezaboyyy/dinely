#!/bin/sh
echo "Starting Dinely (Supabase-backed, no local Postgres)..."
docker compose build
docker compose up -d
