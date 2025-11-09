"""
价格谈判控制器 - 对应Java版本的NegotiationController
提供REST API端点
"""
import logging
from fastapi import APIRouter, HTTPException, UploadFile, File
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from services.negotiation_service import NegotiationService

logger = logging.getLogger(__name__)

# 创建路由器
router = APIRouter(prefix="/api/negotiation", tags=["negotiation"])

# 创建服务实例
negotiation_service = NegotiationService()


class DialogueRequest(BaseModel):
    """对话请求模型"""
    dialogue: str


@router.post("/price", response_class=PlainTextResponse)
async def get_negotiated_price(request: DialogueRequest) -> str:
    """
    通过对话内容获取最终成交价格
    对应Java版本的getNegotiatedPrice方法
    """
    try:
        result = negotiation_service.process_dialogue(request.dialogue)
        return result
    except Exception as e:
        logger.error(f"调用谈判模型时发生错误: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.post("/price/file", response_class=PlainTextResponse)
async def get_negotiated_price_from_file(file: UploadFile = File(...)) -> str:
    """
    通过上传文件获取最终成交价格
    对应Java版本的getNegotiatedPriceFromFile方法
    """
    try:
        # 读取文件内容
        content = await file.read()
        dialogue = content.decode('utf-8')
        
        # 处理对话
        result = negotiation_service.process_dialogue(dialogue)
        return result
    except Exception as e:
        logger.error(f"处理文件时发生错误: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")


@router.get("/health")
async def health_check():
    """健康检查端点"""
    return {"status": "healthy", "message": "价格谈判服务运行正常"}
