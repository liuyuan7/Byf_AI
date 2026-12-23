# BYF·聚途平台 后端镜像：Python 3.13 + Django + gunicorn
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

WORKDIR /app

# 时区
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime

# 先装依赖（利用 Docker 层缓存：代码改动不触发重装）
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt \
    -i https://pypi.tuna.tsinghua.edu.cn/simple

# 拷代码与启动脚本
COPY backend/ ./
COPY deploy/entrypoint.sh /entrypoint.sh
# 防止 Windows 环境编辑后带 CRLF 导致 Linux 容器内执行失败
RUN chmod +x /entrypoint.sh && sed -i 's/\r$//' /entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
