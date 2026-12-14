FROM ghcr.io/ietf-tools/datatracker-app-base:latest
LABEL maintainer="IETF Tools Team <tools-discuss@ietf.org>"

ENV DEBIAN_FRONTEND=noninteractive

# Install needed packages and setup non-root user.
ARG USERNAME=dev
ARG USER_UID=1000
ARG USER_GID=$USER_UID
COPY docker/scripts/app-setup-debian.sh /tmp/library-scripts/docker-setup-debian.sh
RUN sed -i 's/\r$//' /tmp/library-scripts/docker-setup-debian.sh && chmod +x /tmp/library-scripts/docker-setup-debian.sh

RUN apt-get update && export DEBIAN_FRONTEND=noninteractive \
    # Remove imagemagick due to https://security-tracker.debian.org/tracker/CVE-2019-10131
    && apt-get purge -y imagemagick imagemagick-6-common \
    # Install common packages, non-root user
    # Syntax: ./docker-setup-debian.sh [install zsh flag] [username] [user UID] [user GID] [upgrade packages flag] [install Oh My Zsh! flag] [Add non-free packages]
    && bash /tmp/library-scripts/docker-setup-debian.sh "true" "${USERNAME}" "${USER_UID}" "${USER_GID}" "false" "true" "true"

# Setup nginx
COPY docker/scripts/app-setup-nginx.sh /tmp/library-scripts/docker-setup-nginx.sh
RUN sed -i 's/\r$//' /tmp/library-scripts/docker-setup-nginx.sh && chmod +x /tmp/library-scripts/docker-setup-nginx.sh
RUN bash /tmp/library-scripts/docker-setup-nginx.sh
COPY docker/configs/nginx-proxy.conf /etc/nginx/sites-available/default
COPY docker/configs/nginx-502.html /var/www/html/502.html

# Remove library scripts for final image
RUN rm -rf /tmp/library-scripts

# Copy the startup file
COPY docker/scripts/app-init.sh /docker-init.sh
COPY docker/scripts/app-start.sh /docker-start.sh
RUN sed -i 's/\r$//' /docker-init.sh && chmod +rx /docker-init.sh
RUN sed -i 's/\r$//' /docker-start.sh && chmod +rx /docker-start.sh

# Fix user UID / GID to match host
RUN groupmod --gid $USER_GID $USERNAME \
    && usermod --uid $USER_UID --gid $USER_GID $USERNAME \
    && chown -R $USER_UID:$USER_GID /home/$USERNAME \
    || exit 0

# Install idnits3.  The version is pinned here and in the other container
# definitions - grep for @ietf-tools/idnits to bump them together.
# It goes in its own npm prefix so that it can never disturb the idnits2 script
# at /usr/local/bin/idnits that comes from the base image.
RUN npm install -g --prefix /usr/local/idnits3 @ietf-tools/idnits@3.3.0 && \
    ln -sf /usr/local/idnits3/bin/idnits /usr/local/bin/idnits3 && \
    idnits3 --version

# Switch to local dev user
USER dev:dev

# The pip --user and pipx installs below put their commands in ~/.local/bin.
# Put it on PATH for every process in this dev image; the production image
# (dev/build/Dockerfile) installs its dependencies system-wide instead.
ENV PATH=/home/${USERNAME}/.local/bin:${PATH}

# Install current datatracker python dependencies
COPY requirements.txt /tmp/pip-tmp/
RUN pip3 --disable-pip-version-check --no-cache-dir install --user --no-warn-script-location -r /tmp/pip-tmp/requirements.txt
RUN pip3 --disable-pip-version-check --no-cache-dir install --user --no-warn-script-location pylint pylint-common pylint-django

# Install pipx, and with it the formatters that .devcontainer/devcontainer.json
# points to. pipx gives each tool its own venv under ~/.local, so a tool's
# dependencies cannot conflict with the datatracker's. Developers can add
# other tools the same way (pipx install ...).
RUN pip3 --disable-pip-version-check --no-cache-dir install --user --no-warn-script-location pipx
RUN for tool in autopep8 black yapf; do pipx install --pip-args=--no-cache-dir "$tool" || exit 1; done
RUN sudo rm -rf /tmp/pip-tmp

VOLUME [ "/assets" ]
