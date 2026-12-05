# Swagger UI assets are vendored at build time so /api/docs/ needs no CDN at runtime.
FROM node:22-alpine AS swagger
WORKDIR /tmp/swagger
RUN npm pack swagger-ui-dist@5 --silent && tar -xzf swagger-ui-dist-*.tgz

FROM nginx:1.27-alpine
COPY infra/gateway/nginx.conf /etc/nginx/nginx.conf
COPY --from=swagger /tmp/swagger/package/swagger-ui.css /tmp/swagger/package/swagger-ui-bundle.js /tmp/swagger/package/swagger-ui-standalone-preset.js /tmp/swagger/package/favicon-32x32.png /usr/share/nginx/api-docs/
COPY infra/gateway/docs/ /usr/share/nginx/api-docs/
EXPOSE 80
