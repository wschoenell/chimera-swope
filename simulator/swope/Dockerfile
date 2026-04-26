FROM almalinux:latest
RUN dnf install -y libgpiod
COPY ./SwopeTCS /SwopeTCS
RUN ln -s /usr/lib64/libgpiod.so.3 /usr/lib64/libgpiod.so.2 
RUN chmod +x /SwopeTCS
ENTRYPOINT [ "/SwopeTCS" ]