# ── Build stage ──────────────────────────────────────────────
FROM node:22.24.0-alpine AS builder
WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
ARG VITE_API_URL=http://localhost:4004
ENV VITE_API_URL=$VITE_API_URL
ARG VITE_MAX_UPLOAD_SIZE_MB=50
ENV VITE_MAX_UPLOAD_SIZE_MB=$VITE_MAX_UPLOAD_SIZE_MB
# Versión desplegada (el commit), la misma que la imagen de la API: si no
# coinciden, la web avisa de que hay una versión nueva (ver docs/APLICACION.md).
ARG REMAKET_VERSION=dev
ENV VITE_APP_VERSION=$REMAKET_VERSION
RUN npm run build

# ── Serve stage ───────────────────────────────────────────────
FROM nginx:1.31.11-alpine AS runner

COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/templates/default.conf.template

# nginx:alpine processes /etc/nginx/templates/*.template via envsubst on startup
# ENV defaults — overridden by docker-compose environment vars
ENV MAX_UPLOAD_SIZE_MB=50

EXPOSE 80
# worker_shutdown_timeout: al parar, nginx espera a que acaben las peticiones en
# curso, pero los streams de /api/events no acaban: pasados 3 s los corta (los
# navegadores se reconectan) en vez de esperar a que Docker lo mate a los 10 s.
CMD ["nginx", "-g", "daemon off; worker_shutdown_timeout 3s;"]
