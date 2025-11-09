"""
简化的服务器启动脚本
"""
import os
import sys
import logging
from pathlib import Path
from config import Config
import copy

# 添加当前目录到Python路径
sys.path.append(str(Path(__file__).parent))

# 确保必要的目录存在
os.makedirs("logs", exist_ok=True)
os.makedirs("uploads", exist_ok=True)

# 配置简单的日志（从配置读取级别）
_level_name = str(getattr(Config, "LOG_LEVEL", "INFO")).upper()
_level = getattr(logging, _level_name, logging.INFO)
logging.basicConfig(
    level=_level,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/negotiation_system.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)
# 同步设置关键 logger 等级
logging.getLogger().setLevel(_level)
logging.getLogger('uvicorn').setLevel(_level)
logging.getLogger('uvicorn.error').setLevel(_level)
logging.getLogger('uvicorn.access').setLevel(_level)
logging.getLogger('services.negotiation_service').setLevel(_level)

def start_server():
    """启动服务器"""
    try:
        # 尝试导入FastAPI相关模块
        from fastapi import FastAPI
        from fastapi.middleware.cors import CORSMiddleware
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import FileResponse
        import uvicorn
        
        # 创建FastAPI应用
        app = FastAPI(
            title="价格谈判系统",
            description="基于大模型的价格谈判分析系统",
            version="1.0.0"
        )
        
        # 配置CORS
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        # 挂载静态文件
        app.mount("/static", StaticFiles(directory="static"), name="static")
        
        # 添加基本路由
        @app.get("/")
        async def root():
            return FileResponse("static/index.html")
        
        @app.get("/api")
        async def api_info():
            return {
                "message": "价格谈判系统API",
                "version": "1.0.0",
                "status": "running",
                "frontend": "/"
            }
        
        @app.get("/health")
        async def health():
            return {"status": "healthy"}
        
        # 包含谈判控制器
        from controllers.negotiation_controller import router as negotiation_router
        app.include_router(negotiation_router)
        
        logger.info("服务器启动成功！")
        logger.info("访问 http://localhost:8080/docs 查看API文档")
        
        # 自定义 Uvicorn 日志配置，确保 DEBUG 可见
        from uvicorn.config import LOGGING_CONFIG
        log_config = copy.deepcopy(LOGGING_CONFIG)
        # 调整 handlers 等级
        for handler in log_config.get('handlers', {}).values():
            handler['level'] = _level_name
        # 调整各 logger 等级
        for name in ['uvicorn', 'uvicorn.error', 'uvicorn.access', '']:
            if name in log_config.get('loggers', {}):
                log_config['loggers'][name]['level'] = _level_name
        # 添加我们自己的业务 logger
        log_config['loggers']['services.negotiation_service'] = {
            'handlers': ['default'],
            'level': _level_name,
            'propagate': False
        }
        # 启动服务器
        uvicorn.run(app, host="127.0.0.1", port=8080, log_level=_level_name.lower(), log_config=log_config)
        
    except ImportError as e:
        logger.error(f"缺少必要的依赖包: {e}")
        logger.info("请运行: pip install fastapi uvicorn")
    except Exception as e:
        logger.error(f"启动服务器时出错: {e}")

if __name__ == "__main__":
    start_server()
