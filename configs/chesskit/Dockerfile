# check=skip=InvalidDefaultArgInFrom
# Chesskit static site, built from one reviewed upstream commit (versions/chesskit.env).
# Built by scripts/chesskit build; see docs/chesskit.md. Upstream publishes no image.
ARG CHESSKIT_NODE_IMAGE
ARG CHESSKIT_NGINX_IMAGE

FROM ${CHESSKIT_NODE_IMAGE} AS build
ARG CHESSKIT_COMMIT
# BuildKit checks out exactly this commit; no branch or tag is followed.
ADD https://github.com/GuillaumeSD/Chesskit.git#${CHESSKIT_COMMIT} /app
WORKDIR /app
# Firebase Analytics and Sentry error reporting switch on only when their
# NEXT_PUBLIC_* settings are present at build time; none is set, so the served
# site reports to neither. Dependencies are the lockfile's exact versions.
RUN npm ci --no-audit --no-fund
# The build itself runs offline, which also stops the Sentry build plugin's
# own usage telemetry (upstream's next.config.ts has no switch for it).
RUN --network=none NEXT_TELEMETRY_DISABLED=1 npm run build

FROM ${CHESSKIT_NGINX_IMAGE}
COPY --from=build /app/out /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
