"""
Web 服务入口 - FastAPI
"""
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware

from web.api import router as api_router

app = FastAPI(
    title="医保扣款单 OCR 异议台账生成器",
    description="对纸质/扫描件医保扣款单进行 OCR 识别，与 HIS 结算数据对齐，自动生成异议台账",
    version="1.0.0"
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件
static_dir = Path(__file__).parent / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# 配置模板
templates_dir = Path(__file__).parent / "templates"
templates = Jinja2Templates(directory=str(templates_dir))

# 注册 API 路由
app.include_router(api_router, prefix="/api")


@app.get("/")
async def root():
    """首页 - 重定向到 index.html"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/index.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)