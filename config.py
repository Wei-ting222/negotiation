"""
配置文件
"""
import os

# 尝试加载环境变量文件
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # 如果没有dotenv，使用默认值
    pass

class Config:
    """应用配置类"""
    
    # 服务器配置
    SERVER_HOST = os.getenv("SERVER_HOST", "0.0.0.0")
    SERVER_PORT = int(os.getenv("SERVER_PORT", 8080))
    
    # 智谱AI配置
    ZHIPU_API_KEY = os.getenv("ZHIPU_API_KEY", "")
    ZHIPU_API_URL = os.getenv("ZHIPU_API_URL", "https://open.bigmodel.cn/api/paas/v4/chat/completions")
    # 智谱AI模型配置
    # GLM-4-Flash: 快速响应，性价比高（推荐）
    # GLM-4: 更强理解能力，适合复杂场景
    ZHIPU_MODEL = os.getenv("ZHIPU_MODEL", "GLM-4-Flash")

    # Ollama配置
    OLLAMA_API_URL = os.getenv("OLLAMA_API_URL", "http://localhost:11434/api/generate")
    # 推荐模型（按性能排序）：
    # 1. qwen2.5:1.5b - 轻量高效，适合简单对话（推荐默认）
    # 2. qwen2.5:3b - 平衡性能，适合中等复杂度对话
    # 3. qwen2.5:7b - 高准确度，适合复杂对话（需要更好硬件）
    # 4. qwen2.5:14b - 最强准确度（需要高性能硬件）
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:1.5b")

    # ModelScope配置
    MODELSCOPE_API_KEY = os.getenv("MODELSCOPE_API_KEY", "ms-dde8e5b3-819c-4980-9a7a-fb9439e6e97d")
    MODELSCOPE_MODEL = os.getenv("MODELSCOPE_MODEL", "Qwen/Qwen3-VL-8B-Instruct")
    # ModelScope API 使用 OpenAI 兼容格式
    MODELSCOPE_API_URL = os.getenv("MODELSCOPE_API_URL", "https://api-inference.modelscope.cn/v1/chat/completions")
    
    # 大模型调用配置
    MODEL_TIMEOUT = int(os.getenv("MODEL_TIMEOUT", 120))  # 超时时间（秒）
    MAX_RETRIES = int(os.getenv("MAX_RETRIES", 2))  # 最大重试次数
    USE_OLLAMA_FIRST = os.getenv("USE_OLLAMA_FIRST", "true").lower() == "false"  # 是否优先使用Ollama
    MODEL_PRIORITY = os.getenv("MODEL_PRIORITY", "modelscope,ollama,zhipu").lower()  # 模型优先级顺序，逗号分隔
    
  
    
    # 文件上传配置
    UPLOAD_DIR = os.getenv("UPLOAD_DIR", "./uploads")
    MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", 10485760))  # 10MB
    
    # 日志配置
    LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
    LOG_FILE = os.getenv("LOG_FILE", "logs/negotiation_system.log")

    # 默认商品与单价（可在此直接维护）
    PRODUCTS_DEFAULT = {
        "苹果": 3.5,
        "香蕉": 2.0,
        "橙子": 4.0,
        "牛奶": 5.5,
        "可乐": 4.0,
        "面包": 6.0,
        "饼干": 3.0
    }

    # 可选：通过环境变量覆盖/追加（JSON 字符串或用分号分隔的 k:v 列表）
    # 示例：{"苹果":3.8,"酸奶":4.5} 或 "苹果:3.8;酸奶:4.5"
    RAW_PRODUCTS = os.getenv("PRODUCTS", "")

    @classmethod
    def parse_products(cls) -> dict:
        """解析商品配置，返回 {名称: 单价} 字典（默认 + 环境覆盖/追加）"""
        products = dict(cls.PRODUCTS_DEFAULT)
        raw = cls.RAW_PRODUCTS.strip()
        if not raw:
            return products
        # 优先尝试 JSON
        try:
            import json
            data = json.loads(raw)
            if isinstance(data, dict):
                for k, v in data.items():
                    try:
                        products[str(k)] = float(v)
                    except Exception:
                        continue
                return products
        except Exception:
            pass
        # 回退解析 k:v; k:v
        for part in raw.split(";"):
            if not part.strip():
                continue
            if ":" in part:
                k, v = part.split(":", 1)
                k = k.strip()
                try:
                    products[k] = float(v.strip())
                except Exception:
                    continue
        return products
    
    # 创建必要的目录
    @classmethod
    def ensure_directories(cls):
        """确保必要的目录存在"""
        os.makedirs(cls.UPLOAD_DIR, exist_ok=True)
        os.makedirs(os.path.dirname(cls.LOG_FILE), exist_ok=True)
