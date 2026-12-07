# syntax=docker/dockerfile:1
FROM --platform=linux/amd64 node:20-alpine AS build
WORKDIR /app
COPY . .
RUN npm ci \
    && npm run build
FROM build AS test
FROM node:20-alpine
EXPOSE 3000 9229/tcp 5353/udp
CMD ["node", "index.js"]
