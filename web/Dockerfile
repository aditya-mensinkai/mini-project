# Multi-stage frontend image: build with Vite, serve with nginx.
# Stage 1: builder.
FROM node:20-alpine AS builder

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci --no-audit --no-fund

COPY . .
RUN npm run build

# Stage 2: runtime — serve static assets with nginx (no CDN, no remote fonts).
FROM nginx:1.27-alpine

# Disable nginx server tokens and default config.
RUN rm -rf /etc/nginx/conf.d/default.conf

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
