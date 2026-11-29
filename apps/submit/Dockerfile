# The provider price submission service (apps/submit; docs/provider-submissions.md), beside the site's nginx.
# Built from the reader's checkout on the server (~/sarfeh/src) by deploy/sarfeh-site/compose.yml. The code isn't
# copied in: that checkout is mounted at /src, so deploy.sh's `git pull` and a restart update it. Only the
# dependencies live in the image.
FROM python:3.12-slim
COPY constraints.txt apps/submit/requirements.txt /tmp/deps/
RUN pip install --no-cache-dir -r /tmp/deps/requirements.txt -c /tmp/deps/constraints.txt
ENV PYTHONPATH=/src/packages:/src/scripts:/src/apps/submit \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# the server's ubuntu user, who owns ~/sarfeh/state and ~/sarfeh/www (the timer's reader writes them too)
USER 1000:1000
WORKDIR /src
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
CMD ["uvicorn", "--factory", "finops_submit.app:create_app", "--host", "0.0.0.0", "--port", "8000"]
