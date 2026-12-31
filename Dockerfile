FROM ubuntu:24.04
COPY standins/get-tools.sh /tmp/get-tools.sh
RUN bash /tmp/get-tools.sh && rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*.deb
