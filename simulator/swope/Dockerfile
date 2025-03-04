FROM almalinux:latest
RUN dnf install -y libgpiod
COPY ./SwopeTCS /SwopeTCS
RUN chmod +x /SwopeTCS
ENTRYPOINT [ "/SwopeTCS" ]