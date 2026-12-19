# Sarfeh's server test as an app on a container platform (PaaS), for providers that sell no servers (PaastaCloud).
# deploy/paas-bench/deploy.sh builds the context: this file, run.sh, compose.yml and scripts/sarfeh-bench.sh.
FROM debian:bookworm-slim
RUN apt-get update -qq \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
      bash ca-certificates curl fio iputils-ping openssl procps python3 sysbench \
 && rm -rf /var/lib/apt/lists/*
COPY sarfeh-bench.sh run.sh /opt/sarfeh-bench/
RUN chmod 755 /opt/sarfeh-bench/sarfeh-bench.sh /opt/sarfeh-bench/run.sh
ENV PORT=8080
EXPOSE 8080
CMD ["/opt/sarfeh-bench/run.sh"]
