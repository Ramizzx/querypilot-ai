FROM node:24-bookworm-slim AS dependencies
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci

FROM node:24-bookworm-slim AS builder
WORKDIR /web
COPY --from=dependencies /web/node_modules ./node_modules
COPY . .
ARG QP_BACKEND_ORIGIN=http://backend:8000
ARG NEXT_PUBLIC_API_ORIGIN
ARG NEXT_PUBLIC_REPLAY_ONLY=false
ARG NEXT_PUBLIC_GITHUB_URL
ENV QP_BACKEND_ORIGIN=$QP_BACKEND_ORIGIN NEXT_PUBLIC_API_ORIGIN=$NEXT_PUBLIC_API_ORIGIN \
    NEXT_PUBLIC_REPLAY_ONLY=$NEXT_PUBLIC_REPLAY_ONLY NEXT_PUBLIC_GITHUB_URL=$NEXT_PUBLIC_GITHUB_URL \
    NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:24-bookworm-slim
WORKDIR /web
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000 NEXT_TELEMETRY_DISABLED=1
COPY --from=builder --chown=node:node /web/.next/standalone ./
COPY --from=builder --chown=node:node /web/.next/static ./.next/static
COPY --from=builder --chown=node:node /web/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
