# Multi-stage Dockerfile for EEClass India Frontend
# Security standards: Non-root user (nginx:101), read-only root FS, healthcheck

FROM node:20-alpine AS builder

WORKDIR /app

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build

# Runtime Stage: Nginx Alpine
FROM nginx:1.27-alpine

# Use unprivileged port 8080 and configure non-root user
COPY deploy/nginx/frontend-nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/out /usr/share/nginx/html

RUN touch /var/run/nginx.pid && \
    chown -R 101:101 /var/run/nginx.pid /usr/share/nginx/html /var/cache/nginx /var/log/nginx

USER 101:101

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD wget -q -O - http://127.0.0.1:8080/index.html || exit 1

CMD ["nginx", "-g", "daemon off;"]
