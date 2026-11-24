# 人脸服务独立镜像：本机（Windows）无 MSVC 装不了 insightface，改在 Linux 容器内用 gcc 编译
FROM python:3.10-slim

# insightface 需 gcc/g++ 编译 Cython 扩展；opencv 运行需 libgl
# deb.debian.org 直连易 502；Aliyun http CDN 对 gcc-14/libllvm 大包断连 → 改用清华 TUNA https + 加重试
RUN sed -i 's|http://deb.debian.org|https://mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=5 -o Acquire::http::Timeout=60 update \
 && apt-get -o Acquire::Retries=5 -o Acquire::http::Timeout=120 install -y --no-install-recommends \
        build-essential libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app/

# 先装 Cython<3 与 numpy<2，再 --no-build-isolation 编译 insightface 0.7.3（避免 Cython3/numpy2 兼容问题）；pip 走 TUNA 镜像
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple/ "Cython<3" "numpy<2" \
 && pip install --no-cache-dir --no-build-isolation -i https://pypi.tuna.tsinghua.edu.cn/simple/ -r requirements.txt

# 模板库改存独立数据卷（默认 /app/data/face.db → /data/face.db）
ENV DB_URL=sqlite:////data/face.db

EXPOSE 8100
CMD ["uvicorn", "app.main:app", "--app-dir", "/app", "--host", "0.0.0.0", "--port", "8100"]
