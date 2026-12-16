# Build context is the repository root (the screen reads brand/ for logo and colors).
FROM node:22-alpine AS build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY brand /app/brand
COPY frontend ./
RUN npm run build

# Static files plus /api forwarded to the API container; HTTPS comes from the proxy in front.
FROM nginx:1.29-alpine
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/dist /usr/share/nginx/html
