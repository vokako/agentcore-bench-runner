# One template for every task image, in both modes. The task's own files are not modified.
#
#   microVM:    docker build --target tools --build-arg BASE=<task-image> adapter/
#   Instances:  docker build                --build-arg BASE=<original-image> adapter/
#
# Stage "tools" (both modes) adds:
#   /opt/bench/busybox                        static busybox, so the agent installer can
#                                             download even when the image has no
#                                             curl/wget/python3
#   curl + ca-certificates (only if missing)  test scripts commonly apt-get these at grading
#                                             time; on Instances STANDARD mode the runtime has
#                                             no Linux capabilities, so packages go in at
#                                             build time (harmless in PRIVILEGED mode)
#   APT_PACKAGES="pkg ..." adds more packages the same way.
#   If the install fails on a dead mirror (e.g. bullseye-security packages removed from
#   deb.debian.org) and the image ships the commented snapshot.debian.org lines that the
#   official Debian images carry, apt is switched to that snapshot and the install retried.
#   The switch stays in the image so grading-time apt-get uses the same working sources.
#   The image's own ENTRYPOINT/CMD are kept (the microVM harness manages the session).
#
# Final stage (Instances) adds /opt/bench/entry.sh: keeps the container alive and
# answers the runtime health check on :8080/ping.
ARG BASE
FROM busybox:1.36-musl AS bb

FROM ${BASE} AS tools
ARG APT_PACKAGES=""
RUN if command -v apt-get >/dev/null 2>&1; then \
      pkgs="$APT_PACKAGES"; command -v curl >/dev/null 2>&1 || pkgs="$pkgs curl ca-certificates"; \
      if [ -n "$(echo $pkgs)" ]; then \
        if ! { apt-get update && apt-get install -y --no-install-recommends $pkgs; }; then \
          srcs=$(grep -ls '^# deb http://snapshot.debian.org' /etc/apt/sources.list /etc/apt/sources.list.d/*.list); \
          [ -n "$srcs" ] || exit 1; \
          echo "apt install failed; switching to snapshot.debian.org in: $srcs"; \
          sed -i -e 's|^deb http://deb.debian.org|# bench-dead-mirror deb http://deb.debian.org|' \
                 -e 's|^# deb http://snapshot.debian.org|deb http://snapshot.debian.org|' $srcs; \
          echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99-bench-snapshot; \
          apt-get update && apt-get install -y --no-install-recommends $pkgs || exit 1; \
        fi; \
        rm -rf /var/lib/apt/lists/*; \
      fi; \
    fi
COPY --from=bb /bin/busybox /opt/bench/busybox

FROM tools
COPY entry.sh /opt/bench/entry.sh
# Instances only: grading scripts often run "apt-get install -y curl ...". With no Linux
# capabilities dpkg cannot unpack anything, so an upgrade of an already-installed package
# fails the grading. The packages are installed above; this pin keeps apt from upgrading
# them (already-installed packages stay at the installed version).
RUN if [ -d /etc/apt/preferences.d ]; then \
      printf 'Package: *\nPin: release *\nPin-Priority: 50\n' > /etc/apt/preferences.d/99-bench-keep-installed; \
    fi
ENTRYPOINT ["/opt/bench/busybox", "sh", "/opt/bench/entry.sh"]
