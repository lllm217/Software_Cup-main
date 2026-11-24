# 人脸服务 Docker 运行（:8100）

本机（Windows）无 MSVC 编译器/conda，无法直接 `pip install insightface`；改用 Linux 容器，镜像内用 gcc 编译 `insightface==0.7.3`。人脸服务本体代码（`FaceObject/FaceObject/face_service`）不改，仅作为构建上下文。

## 构建

```bash
cd "D:/projects/软件杯/Software_Cup-main"
docker build -f deploy/face-service/Dockerfile -t zhihui-face-service FaceObject/FaceObject/face_service
```

## 启动

```bash
docker run -d --name face-service \
  -p 127.0.0.1:8100:8100 \
  -v zhihui-face-models:/root/.insightface \
  -v zhihui-face-data:/data \
  zhihui-face-service
```

- `zhihui-face-models`：buffalo_l 模型缓存（首次启动自动下载 ≈326MB，之后复用）。
- `zhihui-face-data`：模板库 `face.db`（挂 `/data`，`DB_URL=sqlite:////data/face.db`）。

## 健康检查

```bash
curl -s http://127.0.0.1:8100/health
# {"status":"ok","model":"buffalo_l","threshold":0.45}
```

## 引擎自测（同人/异人区分度）

```bash
docker exec -i face-service python - < deploy/face-service/engine_smoke.py
# 同人(scar)=0.6x  异人(tom vs scar)=0.0x
# PASS ✓
```

## 停止 / 清库

```bash
docker stop face-service && docker rm face-service      # 停止并删容器（卷保留）
docker volume rm zhihui-face-data                       # 清空模板库（连审计日志一起删）
docker volume rm zhihui-face-models                     # 清空模型缓存（需重新下载）
```

## 查看日志 / 审计

```bash
docker logs -f face-service
docker exec face-service python -c "import sqlite3; c=sqlite3.connect('/data/face.db'); [print(r) for r in c.execute('select username,similarity,success,error_code from face_log order by create_time desc limit 30')]"
```

## 安全边界

容器只把 `8100` 映射到**主机回环 `127.0.0.1`**，不暴露公网；主后端在本机通过 `http://127.0.0.1:8100` 转发。
