# RemotiveCar BCM on Eclipse OpenBSW.
#
# Stage "source" clones the Remotive Labs fork of OpenBSW (see README.md) at a pinned tag.
# Stage "posix-build" builds its referenceApp for POSIX FreeRTOS with app/ as the application in
# place of the referenceApp demo; stage "runtime", the default target, only carries the resulting
# ELF.
#
# Stage "board" is the same BCM built for the NXP S32K148EVB, as an S-record to flash. It is only
# built when asked for:
#
#   docker build --target board --output type=local,dest=out .
#
# Build context: this directory (examples/remotive_car/models/bcm/openbsw).

ARG OPENBSW_REPO=https://github.com/remotivelabs/openbsw.git
# A tag of the fork's remotive/main branch: upstream main as of 2026-11-24 (b652de8b) with the
# fork's changes. A tag rather than a commit, because remotive/main is rebuilt rather than
# fast-forwarded and its old commits end up on no branch, where GitHub may drop them; never a
# branch, which would build different code over time. Any ref or reachable commit works here.
ARG OPENBSW_REF=remotive/2026-11-25

# The referenceApp's feature options, shared by both builds: CAN plus transport and UDS (with the
# demo UDS services, for ECU Reset and the software version) over DoCAN on DriverCan. Persistent
# storage and the middleware demo are off; the BCM's DemoSystem does not take them.
ARG OPENBSW_OPTIONS="-DPLATFORM_SUPPORT_CAN=ON -DPLATFORM_SUPPORT_TRANSPORT=ON -DPLATFORM_SUPPORT_UDS=ON -DPLATFORM_SUPPORT_UDS_DEMO_SERVICES=ON -DPLATFORM_SUPPORT_STORAGE=OFF -DPLATFORM_SUPPORT_MIDDLEWARE=OFF"

# The BCM's own settings, passed with app/ as the application, so that changing them only
# recompiles logger.cpp: "BCM" at the start of every log line, and (BCM_LOG_LEVELS) its state
# changes (the APP logger component) and the CAN interface setup at INFO, everything else at WARN.
ARG BCM_OPTIONS="-DREFERENCE_APP_NAME=BCM"
ARG BCM_LOG_LEVELS="WARN,CAN=INFO,APP=INFO"

FROM ubuntu:24.04 AS source

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    cmake \
    git \
    ninja-build \
    python3 \
    && rm -rf /var/lib/apt/lists/*

ARG OPENBSW_REPO
ARG OPENBSW_REF

WORKDIR /openbsw
RUN git init -q . \
    && git remote add origin ${OPENBSW_REPO} \
    && git fetch -q --depth 1 origin ${OPENBSW_REF} \
    && git checkout -q FETCH_HEAD \
    && git rev-parse --short=8 HEAD > /openbsw-commit \
    && echo "OpenBSW ${OPENBSW_REF}: $(git rev-parse HEAD)"

# The builds are layered so that editing app/ does not recompile all of OpenBSW:
#  1. the referenceApp is built with its own demo and the BCM's feature options. This layer is
#     only rebuilt when OPENBSW_REF or the options change.
#  2. the build is configured again with app/ as the application and repeated; ninja only
#     compiles the BCM and what depends on the changed include path.

# The software version that UDS DID F195 reports is derived from what is built: a hash of app/ and
# the OpenBSW commit that OPENBSW_REF resolved to, e.g. bcm-1a2b3c4d+openbsw-f3f03331. The
# container and the board build get the same version from the same sources.
FROM ubuntu:24.04 AS version
COPY --from=source /openbsw-commit /openbsw-commit
COPY app/ /bcm-app/
RUN echo "bcm-$(cd / && find bcm-app -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-8)+openbsw-$(cat /openbsw-commit)" > /bcm-sw-version \
    && echo "BCM software version: $(cat /bcm-sw-version)"

FROM source AS posix-build

# The POSIX build adds classic CAN (every BCM frame is at most 8 bytes, like the DriverCan and
# BodyCan channels) and leaves out ethernet, which would need a TAP device in the container.
ARG OPENBSW_OPTIONS
ENV OPENBSW_OPTIONS="${OPENBSW_OPTIONS} -DPLATFORM_SUPPORT_ETHERNET=OFF -DPLATFORM_CAN0_USE_FD=OFF"
RUN cmake --preset posix-freertos ${OPENBSW_OPTIONS} \
    && cmake --build --preset posix-freertos --target app.referenceApp

# The BCM sends all of its BodyCan frames in the same cycle; up to 8 frames per run (instead of 3)
# lets such a burst leave the 1 ms CAN task at once.
COPY app/ /bcm-app/
COPY --from=version /bcm-sw-version /bcm-sw-version
ARG BCM_OPTIONS
ARG BCM_LOG_LEVELS
RUN cmake --preset posix-freertos ${OPENBSW_OPTIONS} ${BCM_OPTIONS} \
        -DREFERENCE_APP_LOG_LEVELS="${BCM_LOG_LEVELS}" \
        -DREFERENCE_APP_CAN_FRAMES_PER_RUN=8 \
        -DREFERENCE_APP_APPLICATION_DIR=/bcm-app \
        -DREFERENCE_APP_SW_VERSION="$(cat /bcm-sw-version)" \
    && cmake --build --preset posix-freertos --target app.referenceApp

# The S32K148EVB build, with the Arm GNU toolchain that OpenBSW's own development image uses
# (docker/development/Dockerfile at OPENBSW_REF), for either host architecture.
FROM source AS board-build

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    python3-jinja2 \
    python3-jsonschema \
    python3-yaml \
    xz-utils \
    && rm -rf /var/lib/apt/lists/*

ARG TARGETARCH
RUN case "${TARGETARCH}" in \
        amd64) arch=x86_64; sha=8f6903f8ceb084d9227b9ef991490413014d991874a1e34074443c2a72b14dbd ;; \
        arm64) arch=aarch64; sha=2d465847eb1d05f876270494f51034de9ace9abe87a4222d079f3360240184d3 ;; \
        *) echo "unsupported host architecture: ${TARGETARCH}"; exit 1 ;; \
    esac \
    && curl -fsSL -o /tmp/gcc-arm.tar.xz https://developer.arm.com/-/media/Files/downloads/gnu/14.3.rel1/binrel/arm-gnu-toolchain-14.3.rel1-${arch}-arm-none-eabi.tar.xz \
    && echo "${sha} /tmp/gcc-arm.tar.xz" | sha256sum -c \
    && mkdir -p /opt/arm-gnu-toolchain \
    && tar -xf /tmp/gcc-arm.tar.xz -C /opt/arm-gnu-toolchain --strip-components 1 \
    && rm /tmp/gcc-arm.tar.xz
ENV PATH=/opt/arm-gnu-toolchain/bin:${PATH} \
    CC=arm-none-eabi-gcc \
    CXX=arm-none-eabi-g++

# Ethernet stays on, as upstream has it for the board: the s32k148evb platform does not build
# without it (the ENET interrupt handlers are always compiled); the BCM does not use it. IO,
# watchdog and MPU also stay as upstream has them. The S32K1 FlexCAN driver is classic CAN only.
ARG OPENBSW_OPTIONS
RUN cmake --preset s32k148-freertos ${OPENBSW_OPTIONS} \
    && cmake --build --preset s32k148-freertos --config RelWithDebInfo --target app.referenceApp

COPY app/ /bcm-app/
COPY --from=version /bcm-sw-version /bcm-sw-version
# The unused ethernet stack still runs upstream's SOME/IP demo, whose announcements fail every
# second without a network link: SOMEIP and UDP log nothing on the board, so that the console
# shows the BCM. (The POSIX build has no ethernet, so no SOMEIP or UDP component.)
ARG BCM_OPTIONS
ARG BCM_LOG_LEVELS
RUN cmake --preset s32k148-freertos ${OPENBSW_OPTIONS} ${BCM_OPTIONS} \
        -DREFERENCE_APP_LOG_LEVELS="${BCM_LOG_LEVELS},SOMEIP=NONE,UDP=NONE" \
        -DREFERENCE_APP_APPLICATION_DIR=/bcm-app \
        -DREFERENCE_APP_SW_VERSION="$(cat /bcm-sw-version)" \
    && cmake --build --preset s32k148-freertos --config RelWithDebInfo --target app.referenceApp \
    && arm-none-eabi-objcopy -O srec \
        build/s32k148-freertos/executables/referenceApp/application/RelWithDebInfo/app.referenceApp.elf /bcm.srec

# A secured S32K148 locks out the OpenSDA programmer until a mass erase, so refuse to hand out an
# image that would secure it: FSEC, the byte at 0x40C, must be 0xFE (see the fork's
# fix/s32k148-unsecured branch).
RUN fsec=$(awk '/^S214000400/ { print substr($0, 35, 2) }' /bcm.srec) \
    && echo "FSEC: ${fsec}" \
    && test "${fsec}" = "FE"

FROM scratch AS board
COPY --from=board-build /bcm.srec /bcm.srec
COPY --from=version /bcm-sw-version /bcm.version

FROM ubuntu:24.04 AS runtime

# iproute2 and can-utils are only here for troubleshooting from inside the container
# (ip -details link show, candump, cansend).
RUN apt-get update && apt-get install -y --no-install-recommends \
    can-utils \
    iproute2 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=posix-build /openbsw/build/posix-freertos/executables/referenceApp/application/Release/app.referenceApp.elf /usr/local/bin/bcm
COPY run-bcm.sh /usr/local/bin/run-bcm

# SocketCAN interfaces, as handed to the container by RemotiveBus: CAN_0 is DriverCan and CAN_1 is
# BodyCan. Classic CAN, see the POSIX build above.
ENV OPENBSW_CAN0_IF=drivercan \
    OPENBSW_CAN1_IF=bodycan \
    OPENBSW_CAN_FD=0

# run-bcm restarts the BCM after a UDS ECU Reset, see run-bcm.sh.
CMD ["run-bcm"]
