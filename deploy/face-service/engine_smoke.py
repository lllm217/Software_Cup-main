"""引擎冒烟测试：在 face-service 容器内运行，验证模型加载 + 同人/异人区分度。

用法（宿主侧）:
    docker exec -i face-service python - < deploy/face-service/engine_smoke.py
"""
import sys
from pathlib import Path

sys.path.insert(0, "/app")
from app.engine import cosine, decode_image, extract, get_engine

TEST = Path("/app/data/test")


def emb(name):
    r = extract(decode_image((TEST / name).read_bytes()))
    assert "embedding" in r, f"{name}: {r}"
    return r


get_engine()
a = emb("tom1.jpg"); c = emb("scar1.jpg"); d = emb("scar2.jpg")
same = cosine(c["embedding"], d["embedding"])
diff = cosine(a["embedding"], c["embedding"])
diff2 = cosine(a["embedding"], d["embedding"])
print(f"同人(scar)={same:.4f}  异人(tom vs scar)={diff:.4f}/{diff2:.4f}")
assert same > 0.40 and diff < 0.30 and diff2 < 0.30
print("PASS ✓")
