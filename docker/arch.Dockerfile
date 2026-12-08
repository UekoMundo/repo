FROM vineelsai/arch

RUN pacman -Syyu --noconfirm
RUN pacman -S --noconfirm -y python go git cmake unzip curl wget base-devel libx11 libxft libxinerama cargo

RUN useradd -ms /bin/bash build
RUN mkdir -p /home/build
USER build
WORKDIR /home/build
