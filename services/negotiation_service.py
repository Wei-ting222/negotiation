"""
价格谈判服务 - 核心业务逻辑
复刻Java版本的NegotiationService
"""
import re
import requests
import logging
from typing import Optional, Dict, Any, List
from config import Config

logger = logging.getLogger(__name__)

class NegotiationService:
    """价格谈判服务类"""
    
    # 构造函数，初始化配置和关键词
    def __init__(self):
        self.config = Config()
        # 预定义商品价格表（优先来自环境变量配置）
        self.product_prices = self.config.parse_products()
        # 预编译商品匹配正则（最长优先）
        self.product_regex = self.build_product_regex(list(self.product_prices.keys()))
        logger.info(f"🧩 商品配置加载完成，数量: {len(self.product_prices)} | 列表: {list(self.product_prices.keys())}")
        # 谈判关键词列表（按优先级排序）
        self.keywords = [
            # 高优先级：明确成交价格关键词
            "成交价", "成交价格", "最终价", "最终价格", "成交金额", "成交价", "实价", "真价", "一口价", 
            "最低价", "特价", "优惠价", "打折价", "促销价", "活动价", "会员价", "批发价", "成本价",
            "亏本价", "友情价", "内部价", "员工价", "熟人价", "老客户价", "回头客价",
            
            # 高优先级：同意/确定类关键词
            "成交", "同意", "行吧", "好吧", "可以", "那就", "算了", "定了", "确定", "敲定", 
            "就这么定了", "一言为定", "成交吧", "可以了", "行", "好", "成", "定", "敲",
            
            # 高优先级：就这个价格类关键词
            "就这个价格", "同意价格", "就按你说的", "就这样吧", "算了吧", "那就这样", "成交了", 
            "拿走吧", "拿去吧", "成交价格", "最终成交", "最后价格",
            
            # 高优先级：成义价/诚意价类关键词
            "成义价", "成义", "诚意价", "诚意", "给你一个成义价", "给您一个成义价", 
            "给你一个诚意价", "给您一个诚意价",
            
            # 中优先级：最后/就类关键词
            "最后", "就", "那就", "算了算了", "开个张", "图个吉利", "就当交个朋友", "以后多带朋友",
            
            # 中优先级：拿走/卖你类关键词
            "拿走", "拿去吧", "卖你", "卖给你", "给你", "给您",
            
            # 低优先级：还价类关键词
            "便宜点", "便宜些", "便宜一些", "便宜一点", "便宜些吧", "便宜点吧", "便宜一点吧",
            "太贵了", "贵了", "贵", "价格高", "价高", "能不能便宜", "能便宜点吗", "能便宜些吗",
            "便宜多少", "便宜几块", "便宜几元", "便宜点行吗", "便宜点可以吗", "便宜点好吗",
            "砍价", "还价", "讲价", "议价", "讨价还价", "商量价格", "商量价钱", "谈价格",
            "谈价钱", "价格商量", "价钱商量", "价格谈判", "价钱谈判", "价格协商", "价钱协商",
            "能不能少", "能少点吗", "能少些吗", "少点", "少些", "少一点", "少一些",
            "打个折", "给个折扣", "给个优惠", "给个特价", "给个活动价", "给个会员价",
            "老客户", "回头客", "熟人", "朋友", "交个朋友", "图个吉利", "开个张", "冲个量",
            
            # 低优先级：报价类关键词
            "原价", "给你", "卖你", "价格", "多少钱", "售价", "标价", "定价", "报价", "要价",
            "卖价", "零售价", "市场价", "正常价", "标准价", "官方价", "指导价", "建议价",
            "多少钱", "什么价", "什么价钱", "价格多少", "价钱多少", "卖多少", "要多少",
            "收多少", "多少元", "多少块", "多少人民币", "多少rmb", "多少￥", "多少¥",
            "成本", "成本价", "进价", "批发价"
        ]
    
    # 主调用函数：处理对话并返回最终价格
    def process_dialogue(self, dialogue: str) -> str:
        """
        主调用函数：处理对话并返回最终价格
        新版本：按商品分段，主商品优先，插入体标注返回
        """
        try:
            logger.info("➡️ 开始处理对话...")
            logger.debug(f"原始对话\n{dialogue}")
            # 0. 无商品配置则维持旧路径（时序→模型）
            if not self.product_prices:
                logger.info("⚠️ 未配置商品，走通用价格解析路径")
                timeline_result = self.analyze_price_timeline(dialogue)
                if timeline_result and timeline_result.get('confidence', 0) >= 0.7:
                    logger.info(f"✅ 通用路径-时序命中: price={timeline_result['price']} conf={timeline_result['confidence']:.3f}")
                    return self.format_price_with_unit(timeline_result['price'], dialogue)
                model_result = self.invoke_negotiation_model(dialogue)
                logger.info(f"🛟 通用路径-模型兜底: price={model_result}")
                return self.format_price_with_unit(model_result, dialogue)

            # 1. 商品分段与插入体检测
            cleaned = self.clean_transcript_format(dialogue)
            logger.debug(f"清理后对话\n{cleaned}")
            segments, main_product, product_order, rejected_products = self.segment_dialogue_by_products(cleaned)
            logger.info(f"🧱 分段完成，段数: {len(segments)} | 主体: {main_product} | 顺序: {product_order} | 拒绝: {rejected_products}")
            if not segments or not main_product:
                # 无法分段，尝试通用路径兜底
                logger.warning("未识别到商品分段，进入通用兜底路径")
                timeline_result = self.analyze_price_timeline(cleaned)
                if timeline_result and timeline_result.get('confidence', 0) >= 0.7:
                    # 无商品时只返回价格
                    logger.info(f"✅ 兜底-时序命中: price={timeline_result['price']} conf={timeline_result['confidence']:.3f}")
                    return self.format_price_with_unit(timeline_result['price'], cleaned)
                # 兜底返回0元
                logger.error("兜底失败，返回0元")
                return "0元"

            # 2. 优先检测"组合总价"：如"牛奶和面包一共10元/都算10/打包10"等
            bundle_total = self.detect_bundle_total(cleaned)
            if bundle_total:
                # 如果返回了原始商品名（包含通用词汇），使用原始名称
                if 'original_names' in bundle_total:
                    combined_name = "和".join(bundle_total['original_names'])
                else:
                    combined_name = "和".join(bundle_total['products'])
                price_fmt = self.format_price_with_unit(bundle_total['price'], cleaned)
                output = f"{combined_name}{price_fmt}"
                logger.info(f"📦 识别组合总价优先返回: {output}")
                return output

            # 3. 计算各段价格，按商品聚合并取最后有效价（排除被拒绝的插入体）
            product_to_price = self.compute_prices_for_segments(segments, main_product, rejected_products)
            logger.info(f"💰 价格计算完成: {product_to_price}")

            # 4. 组装输出：主商品优先，其余标注为插入体（排除被拒绝的）
            final_output = self.format_output_with_inserts(main_product, product_to_price, product_order, rejected_products)
            logger.info(f"📤 最终输出:\n{final_output}")
            return final_output
        except Exception as e:
            logger.error(f"❌ 处理对话时发生错误: {e}")
            return "0元"  # 默认返回 0元

    # 构建商品正则
    def build_product_regex(self, names: List[str]):
        try:
            if not names:
                return None
            # 按长度降序，避免短词抢长词
            escaped = [re.escape(n) for n in sorted(names, key=len, reverse=True) if n]
            pattern = "(" + "|".join(escaped) + ")"
            logger.info(f"🧪 商品正则构建: {pattern}")
            return re.compile(pattern)
        except Exception as e:
            logger.error(f"商品正则构建失败: {e}")
            return None

    # 在文本中检测商品名（返回命中的第一个，已按长度优先）
    def detect_product_in_text(self, text: str) -> Optional[str]:
        try:
            if not self.product_regex:
                return None
            m = self.product_regex.search(text)
            if m:
                logger.debug(f"🔎 行命中商品: {m.group(1)} | 行: {text}")
                return m.group(1)
            return None
        except Exception as e:
            logger.error(f"商品检测失败: {e}")
            return None

    # 检测文本中是否包含拒绝信号（改进版：更精确的位置匹配）
    def detect_rejection_signal(self, text: str, product: str) -> bool:
        """
        检测文本中是否包含对特定商品的拒绝信号
        返回True表示该商品被拒绝
        改进：只匹配最靠近拒绝关键词的商品，避免误判
        """
        # 拒绝关键词列表
        rejection_keywords = [
            '下次', '下次吧', '下次再', '下次再说', '下次再买', '下次再看',
            '不要', '不要了', '不用', '不用了', '不需要', '不需要了',
            '算了', '算了吧', '算了算', '不要算', '不用算',
            '暂时不要', '暂时不用', '暂时不需要',
            '以后再', '以后再说', '以后再买', '以后再要',
            '先不要', '先不用', '先不需要',
            '不买', '不买了', '不拿', '不拿了',
            '先不', '先不要', '先不用',
            '这次不要', '这次不用', '这次不需要',
            '现在不要', '现在不用', '现在不需要'
        ]
        
        # 如果文本中没有该商品，直接返回False
        if product not in text:
            return False
        
        # 查找文本中所有商品名（包括当前商品和其他商品）
        # 这里需要知道所有可能的商品名，但我们只有当前商品
        # 使用正则表达式查找所有商品名
        all_product_positions = []
        if self.product_regex:
            for match in self.product_regex.finditer(text):
                prod_name = match.group(1)
                all_product_positions.append({
                    'name': prod_name,
                    'start': match.start(),
                    'end': match.end()
                })
        
        # 如果正则匹配失败，使用简单查找
        if not all_product_positions:
            start = 0
            while True:
                pos = text.find(product, start)
                if pos == -1:
                    break
                all_product_positions.append({
                    'name': product,
                    'start': pos,
                    'end': pos + len(product)
                })
                start = pos + 1
        
        # 检查每个拒绝关键词
        for keyword in rejection_keywords:
            keyword_positions = []
            start = 0
            while True:
                pos = text.find(keyword, start)
                if pos == -1:
                    break
                keyword_positions.append((pos, pos + len(keyword)))
                start = pos + 1
            
            for kw_start, kw_end in keyword_positions:
                # 找到最靠近这个拒绝关键词的商品
                closest_product = None
                min_distance = float('inf')
                
                for prod_info in all_product_positions:
                    prod_start = prod_info['start']
                    prod_end = prod_info['end']
                    
                    # 计算距离（拒绝关键词和商品名之间的字符数）
                    if kw_end <= prod_start:
                        # 拒绝关键词在商品名之前
                        distance = prod_start - kw_end
                    elif prod_end <= kw_start:
                        # 商品名在拒绝关键词之前
                        distance = kw_start - prod_end
                    else:
                        # 有重叠，距离为0
                        distance = 0
                    
                    # 只考虑距离在15个字符以内的情况
                    if distance <= 15:
                        if distance < min_distance:
                            min_distance = distance
                            closest_product = prod_info['name']
                
                # 如果最靠近拒绝关键词的商品就是当前商品，则认为当前商品被拒绝
                if closest_product == product:
                    logger.debug(f"🚫 检测到拒绝信号 | 商品: {product} | 关键词: {keyword} | 位置: {kw_start}-{kw_end} | 距离: {min_distance}")
                    return True
        
        return False

    # 在一行中检测所有商品（改进：支持一行多商品）
    def detect_all_products_in_line(self, line: str) -> List[tuple]:
        """
        在一行中检测所有商品，返回 [(product, start_pos, end_pos), ...]
        按出现位置排序
        """
        if not self.product_regex:
            return []
        
        products = []
        # 使用finditer找到所有匹配
        for match in self.product_regex.finditer(line):
            product = match.group(1)
            products.append((product, match.start(), match.end()))
        
        # 按位置排序
        products.sort(key=lambda x: x[1])
        return products

    # 按商品将对话分段，并返回段列表与主商品
    def segment_dialogue_by_products(self, cleaned_dialogue: str):
        try:
            raw_lines = cleaned_dialogue.split('\n')
            lines = [l.strip() for l in raw_lines if l.strip()]
            segments = []  # [{product, text, rejected}]
            current_product = None
            current_text_parts = []
            main_product = None
            product_order: List[str] = []
            current_start_idx = None
            rejected_products = set()  # 记录被拒绝的商品

            def flush_segment():
                if current_product and current_text_parts:
                    seg_text = '\n'.join(current_text_parts)
                    seg_end_idx = current_start_idx + len(current_text_parts) - 1 if current_start_idx is not None else None
                    # 检查该段是否包含拒绝信号
                    # 重要：主商品不应该被标记为拒绝（或者需要非常强的证据）
                    is_rejected = False
                    if current_product != main_product:
                        # 非主商品，正常检查拒绝信号
                        is_rejected = self.detect_rejection_signal(seg_text, current_product)
                    else:
                        # 主商品：只有在非常明确的情况下才标记为拒绝
                        # 例如：整段都是拒绝的内容，或者有非常强的拒绝信号
                        # 这里暂时不标记主商品为拒绝，除非有非常明确的证据
                        # 可以通过检查段内是否有明确的主商品拒绝信号
                        # 但为了安全，暂时跳过主商品的拒绝检测
                        is_rejected = False
                    
                    if is_rejected:
                        rejected_products.add(current_product)
                        logger.debug(f"🚫 标记为拒绝 | 商品: {current_product}")
                    
                    segments.append({
                        'product': current_product,
                        'text': seg_text,
                        'start_line': current_start_idx,
                        'end_line': seg_end_idx,
                        'lines_count': len(current_text_parts),
                        'rejected': is_rejected
                    })
                    logger.debug(f"[分段] 完成段 | 商品: {current_product} | 拒绝: {is_rejected} | 行: {current_start_idx}-{seg_end_idx} | 行数: {len(current_text_parts)}")

            for idx, line in enumerate(lines):
                # 改进：检测一行中的所有商品
                products_in_line = self.detect_all_products_in_line(line)
                
                if products_in_line:
                    # 检查这一行是否包含拒绝信号（但不立即标记主商品为拒绝）
                    for p, start_pos, end_pos in products_in_line:
                        # 如果该商品不是主商品，或者主商品还未确定，检查拒绝信号
                        if p != main_product or main_product is None:
                            if self.detect_rejection_signal(line, p):
                                rejected_products.add(p)
                                logger.debug(f"🚫 检测到拒绝信号 | 商品: {p} | 行: {line}")
                        # 如果是主商品，需要更强的证据才标记为拒绝（暂时跳过，在段结束时再检查）
                    
                    # 处理一行中的多个商品
                    # 如果一行中有多个商品，需要判断主要讨论的商品
                    # 策略：如果第一个商品和当前商品相同，继续当前段
                    #       如果第一个商品和当前商品不同，切换到第一个商品
                    #       但如果后面还有其他商品，且当前商品不是主商品，可能需要考虑切换
                    first_product = products_in_line[0][0]
                    last_product = products_in_line[-1][0]
                    
                    # 如果当前没有商品，使用第一个商品
                    if current_product is None:
                        current_product = first_product
                        main_product = main_product or first_product
                        current_text_parts = [line]
                        if first_product not in product_order:
                            product_order.append(first_product)
                        current_start_idx = idx
                        logger.debug(f"🧭 进入新主题: {first_product}")
                    else:
                        # 如果第一个商品和当前商品不同，需要切换
                        if first_product != current_product:
                            # 检查是否是回到主商品
                            if first_product == main_product and current_product != main_product:
                                # 从插入体回到主商品
                                flush_segment()
                                current_product = first_product
                                current_text_parts = [line]
                                current_start_idx = idx
                                logger.debug(f"🔙 回到主商品: {first_product}")
                            else:
                                # 切换到新的插入体
                                flush_segment()
                                current_product = first_product
                                current_text_parts = [line]
                                if first_product not in product_order:
                                    product_order.append(first_product)
                                current_start_idx = idx
                                logger.debug(f"🔀 切换到插入体/新主题: {first_product}")
                        else:
                            # 第一个商品和当前商品相同
                            # 但如果一行中有多个商品，需要考虑是否切换
                            if len(products_in_line) > 1:
                                # 检查后面的商品
                                for p, start_pos, end_pos in products_in_line[1:]:
                                    if p != current_product:
                                        # 如果后面的商品和当前商品不同
                                        if p == main_product and current_product != main_product:
                                            # 在插入体段中提到了主商品，切换回主商品
                                            flush_segment()
                                            current_product = main_product
                                            current_text_parts = [line]
                                            current_start_idx = idx
                                            logger.debug(f"🔙 在行内回到主商品: {main_product}")
                                            break
                                        elif current_product == main_product and p != main_product:
                                            # 在主商品段中提到了其他商品，切换到插入体
                                            flush_segment()
                                            current_product = p
                                            current_text_parts = [line]
                                            if p not in product_order:
                                                product_order.append(p)
                                            current_start_idx = idx
                                            logger.debug(f"🔀 在行内切换到插入体: {p}")
                                            break
                                else:
                                    # 没有切换，继续当前段
                                    current_text_parts.append(line)
                            else:
                                # 只有一个商品，继续当前段
                                current_text_parts.append(line)
                else:
                    # 当前行没有商品，检查是否包含拒绝信号
                    if current_product is not None:
                        # 检查是否有拒绝信号指向当前商品（但不标记主商品为拒绝）
                        if current_product != main_product:
                            if self.detect_rejection_signal(line, current_product):
                                rejected_products.add(current_product)
                                logger.debug(f"🚫 在非商品行检测到拒绝信号 | 商品: {current_product} | 行: {line}")
                        # 检查这一行是否提到主商品（可能回到主商品）
                        if main_product and main_product in line and current_product != main_product:
                            # 回到主商品
                            flush_segment()
                            current_product = main_product
                            current_text_parts = [line]
                            current_start_idx = idx
                            logger.debug(f"🔙 在非商品行回到主商品: {main_product}")
                        else:
                            current_text_parts.append(line)
                    else:
                        # 还未进入任何商品主题，跳过
                        continue

            flush_segment()
            
            # 标记所有被拒绝的段
            for seg in segments:
                if seg['product'] in rejected_products:
                    seg['rejected'] = True
            
            for i, seg in enumerate(segments):
                preview = seg['text'][:60].replace('\n', ' ')
                rejected_mark = " [已拒绝]" if seg.get('rejected') else ""
                logger.debug(f"[分段] 段#{i} | 商品: {seg['product']}{rejected_mark} | 行: {seg.get('start_line')}-{seg.get('end_line')} | 预览: {preview}")
            
            return segments, main_product, product_order, rejected_products
        except Exception as e:
            logger.error(f"分段失败: {e}")
            return [], None, [], set()

    # 计算各段价格，按商品取最后一个有效价，否则回退默认单价（排除被拒绝的插入体）
    def compute_prices_for_segments(self, segments: List[Dict[str, Any]], main_product: str, rejected_products: set = None) -> Dict[str, str]:
        if rejected_products is None:
            rejected_products = set()
        
        if not segments or not main_product:
            return {}
        
        product_to_price: Dict[str, str] = {}
        
        # 收集所有主商品相关的段
        # 重要：主商品不应该被拒绝，即使被标记为拒绝也要包含（防止误判）
        all_main_segments = [seg for seg in segments 
                            if seg['product'] == main_product]
        
        # 处理主商品：合并所有主商品段，找到最终成交价
        if all_main_segments:
            # 合并所有主商品段的文本，按行号排序确保顺序正确
            all_main_segments.sort(key=lambda s: s.get('start_line', 0))
            main_text = '\n'.join([seg['text'] for seg in all_main_segments])
            logger.debug(f"🧮 主商品价格分析 | 商品: {main_product} | 合并文本长度: {len(main_text)} | 段数: {len(all_main_segments)}")
            logger.debug(f"🧮 主商品合并文本: {main_text}")
            result = self.analyze_price_timeline(main_text)
            logger.debug(f"🧮 主商品时序结果 | {result}")
            
            if result and result.get('price') and result.get('price') != '0':
                price = result['price']
            else:
                # 回退默认单价
                unit = self.product_prices.get(main_product)
                if unit is not None:
                    price = str(unit)
                    logger.debug(f"↩️ 使用默认单价 | 商品: {main_product} | 单价: {price}")
                else:
                    price = None
            
            if price:
                product_to_price[main_product] = self.format_price_with_unit(price, main_text)
                logger.debug(f"✅ 主商品结果确定 | 商品: {main_product} | 价格: {product_to_price[main_product]}")
        
        # 处理插入体：单独计算每个插入体的价格（排除被拒绝的）
        for seg in segments:
            product = seg['product']
            # 跳过主商品和被拒绝的插入体
            if product == main_product:
                continue
            if product in rejected_products or seg.get('rejected', False):
                logger.debug(f"⏭️ 跳过被拒绝的插入体 | 商品: {product}")
                continue
            
            text = seg['text']
            price = None
            logger.debug(f"🧮 插入体价格分析 | 商品: {product} | 行: {seg.get('start_line')}-{seg.get('end_line')} | 长度: {len(text)}")
            result = self.analyze_price_timeline(text)
            logger.debug(f"🧮 插入体时序结果 | {result}")
            
            if result and result.get('price') and result.get('price') != '0':
                price = result['price']
            if not price:
                # 回退默认单价
                unit = self.product_prices.get(product)
                if unit is not None:
                    price = str(unit)
                    logger.debug(f"↩️ 使用默认单价 | 商品: {product} | 单价: {price}")
            
            if price:
                product_to_price[product] = self.format_price_with_unit(price, text)
                logger.debug(f"✅ 插入体结果确定 | 商品: {product} | 价格: {product_to_price[product]}")
        
        return product_to_price

    # 输出格式：主商品优先，其它加插入体标注（排除被拒绝的）
    def format_output_with_inserts(self, main_product: str, product_to_price: Dict[str, str], product_order: List[str], rejected_products: set = None) -> str:
        if rejected_products is None:
            rejected_products = set()
        
        if not product_to_price:
            return "0元"
        outputs: List[str] = []
        # 主体优先
        if main_product in product_to_price:
            outputs.append(f"{main_product}{product_to_price[main_product]}")
        # 其余按出现顺序输出（排除被拒绝的）
        for product in product_order:
            if product == main_product:
                continue
            # 跳过被拒绝的商品
            if product in rejected_products:
                logger.debug(f"⏭️ 输出时跳过被拒绝的商品 | 商品: {product}")
                continue
            price = product_to_price.get(product)
            if price:
                outputs.append(f"[插入体] {product}{price}")
        # 补充任何未在顺序列表中的条目（理论上不会发生）
        for product, price in product_to_price.items():
            if product == main_product or product in product_order:
                continue
            # 跳过被拒绝的商品
            if product in rejected_products:
                continue
            outputs.append(f"[插入体] {product}{price}")
        return "\n".join(outputs)

    # 智能时序分析：分析对话中价格变化的时序，找到最终成交价格
    def analyze_price_timeline(self, dialogue: str) -> Optional[Dict[str, Any]]:
        """
        智能时序分析：分析对话中价格变化的时序，找到最终成交价格
        返回格式：{'price': 'xxx', 'confidence': 0.0-1.0, 'reason': 'xxx'}
        """
        try:
            logger.debug("[时序] 开始时序分析…")
            # 1. 提取所有价格点
            price_points = self.extract_all_price_points(dialogue)
            if not price_points:
                logger.debug("[时序] 未找到任何价格点")
                return None
            
            # 2. 分析价格变化趋势
            final_price = self.determine_final_price(price_points, dialogue)
            
            # 3. 计算置信度
            confidence = self.calculate_confidence(final_price, price_points, dialogue)
            logger.debug(f"[时序] 最终选择价格: {final_price['price']} | 理由: {final_price['reason']} | 置信度: {confidence:.3f}")
            
            return {
                'price': final_price['price'],
                'confidence': confidence,
                'reason': final_price['reason']
            }
            
        except Exception as e:
            logger.error(f"时序分析出错: {e}")
            return None

    # 提取对话中所有的价格点
    def extract_all_price_points(self, dialogue: str) -> List[Dict[str, Any]]:
        """提取对话中所有的价格点（增强：支持“4块5”“4块半”等口语表达）"""
        price_points: List[Dict[str, Any]] = []
        
        # 首先清理对话内容，移除时间戳和说话人标识
        cleaned_dialogue = self.clean_transcript_format(dialogue)
        logger.debug(f"[提取] 清理后文本长度: {len(cleaned_dialogue)}")

        # 为避免重复计数，记录已匹配的区间
        matched_spans: List[range] = []

        def add_point(numeric_price: str, span: tuple):
            start, end = span
            # 提取上下文（窗口扩大到前后30字符，提高语义判定准确率）
            context = cleaned_dialogue[max(0, start-30):min(len(cleaned_dialogue), end+30)]
            price_type = self.classify_price_type(context, numeric_price)
            price_points.append({
                'price': numeric_price,
                'position': start,
                'context': context,
                'type': price_type
            })
            logger.debug(f"[提取] 命中价格: {numeric_price} | 位置: {start} | 类型: {price_type} | 上下文: {context}")
            matched_spans.append(range(start, end))

        def is_overlapped(span: tuple) -> bool:
            s, e = span
            r = range(s, e)
            return any(len(set(r).intersection(ms)) > 0 for ms in matched_spans)

        # 简易中文数字映射（常见口语）：
        def cn_digit_to_int(ch: str) -> Optional[int]:
            mapping = {
                '零': 0, '〇': 0,
                '一': 1, '壹': 1,
                '二': 2, '两': 2, '贰': 2,
                '三': 3, '叁': 3,
                '四': 4, '肆': 4,
                '五': 5, '伍': 5,
                '六': 6, '陆': 6,
                '七': 7, '柒': 7,
                '八': 8, '捌': 8,
                '九': 9, '玖': 9,
            }
            return mapping.get(ch)

        def parse_cn_integer(text: str) -> Optional[int]:
            """解析中文数字（支持到百位）：十/百/两/零/〇/壹贰叁肆伍陆柒捌玖拾佰"""
            if not text:
                return None
            units = {
                '十': 10, '拾': 10,
                '百': 100, '佰': 100,
            }
            total = 0
            num_buffer: Optional[int] = None
            i = 0
            while i < len(text):
                ch = text[i]
                if ch in units:
                    unit_val = units[ch]
                    digit = num_buffer if num_buffer is not None else 1
                    total += digit * unit_val
                    num_buffer = None
                else:
                    d = cn_digit_to_int(ch)
                    if d is None:
                        # 非可识别字符，跳过（容错）
                        pass
                    else:
                        num_buffer = d
                i += 1
            if num_buffer is not None:
                total += num_buffer
            # 处理仅出现“十/百”这类，例如“十”“百”
            if total == 0:
                # 若有单位字符但未累积到，尝试按单位=10/100
                if any(u in text for u in ('十', '拾')):
                    return 10
                if any(u in text for u in ('百', '佰')):
                    return 100
            return total if total > 0 else None

        # 1) 口语小数：4块5 / 4元5 / 5块2（= x.y）
        pattern_tenth = re.compile(r'(\d+)\s*(?:元|块)\s*(\d)\s*(?:毛|角)?')
        for m in pattern_tenth.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole = int(m.group(1))
            tenth = int(m.group(2))
            price_val = f"{whole}.{tenth}"
            add_point(price_val, span)

        # 2) 半：4块半 / 4元半 (= x.5)
        pattern_half = re.compile(r'(\d+)\s*(?:元|块)\s*半')
        for m in pattern_half.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole = int(m.group(1))
            price_val = f"{whole}.5"
            add_point(price_val, span)

        # 3) 毛（角）：4块8毛 / 4块5毛5 (= x.8 / x.55)
        pattern_mao = re.compile(r'(\d+)\s*(?:元|块)\s*(\d)\s*(?:毛|角)\s*(\d)?')
        for m in pattern_mao.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole = int(m.group(1))
            tenth = int(m.group(2))
            hundredth = m.group(3)
            if hundredth is not None and hundredth != '':
                price_val = f"{whole}.{tenth}{int(hundredth)}"
            else:
                price_val = f"{whole}.{tenth}"
            add_point(price_val, span)

        # 4) 中文：两块五 / 两块半 / 四块八毛 / 四块五毛五
        cn_whole = r'[一二两三四五六七八九壹贰叁肆伍陆柒捌玖]'
        cn_digit = r'[一二三四五六七八九壹贰叁肆伍陆柒捌玖]'
        cn_comp = r'[零〇一二两三四五六七八九十百壹贰叁肆伍陆柒捌玖拾佰]+'

        # 两块五 -> 2.5
        # 复合：十二块五、二十五块八（=12.5 / 25.8）
        pattern_cn_tenth = re.compile(fr'({cn_comp})\s*(?:元|块|块钱)\s*({cn_digit})')
        for m in pattern_cn_tenth.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole_cn = m.group(1)
            tenth_cn = m.group(2)
            whole = parse_cn_integer(whole_cn) or cn_digit_to_int(whole_cn) or 0
            tenth = cn_digit_to_int(tenth_cn) or 0
            price_val = f"{whole}.{tenth}"
            add_point(price_val, span)

        # 两块半 -> 2.5
        # 复合：十二块半 / 二十五块半 (=12.5 / 25.5)
        pattern_cn_half = re.compile(fr'({cn_comp})\s*(?:元|块|块钱)\s*半')
        for m in pattern_cn_half.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole_cn = m.group(1)
            whole = parse_cn_integer(whole_cn) or cn_digit_to_int(whole_cn) or 0
            price_val = f"{whole}.5"
            add_point(price_val, span)

        # 复合：四/十二/二十五块八毛 / 四块五毛五 -> 4.8 / 12.8 / 25.8 / 4.55
        pattern_cn_mao = re.compile(fr'({cn_comp})\s*(?:元|块|块钱)\s*({cn_digit})\s*毛\s*({cn_digit})?')
        for m in pattern_cn_mao.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            whole = parse_cn_integer(m.group(1)) or cn_digit_to_int(m.group(1)) or 0
            tenth = cn_digit_to_int(m.group(2)) or 0
            hundredth = cn_digit_to_int(m.group(3)) if m.group(3) else None
            if hundredth is not None:
                price_val = f"{whole}.{tenth}{hundredth}"
            else:
                price_val = f"{whole}.{tenth}"
            add_point(price_val, span)

        # 5) 带单位的十进制/整数：如 5.5元 / 5元 / 5块 / ￥5.5
        pattern_unit_decimal = re.compile(r'(\d+(?:\.\d+)?)\s*(?:元|RMB|￥|块|块钱)')
        for m in pattern_unit_decimal.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            price_val = m.group(1)
            add_point(price_val, span)

        # 6) 纯数字后接“元整”等：如 10元整 / 8元整
        pattern_yuan_zheng = re.compile(r'(\d+(?:\.\d+)?)\s*元整')
        for m in pattern_yuan_zheng.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            price_val = m.group(1)
            add_point(price_val, span)

        # 7) 最后兜底：裸数字（可能包含噪声，放在最后，且不与已匹配区间重叠）
        pattern_bare = re.compile(r'(?<!\d)(\d+(?:\.\d+)?)(?!\d)')
        for m in pattern_bare.finditer(cleaned_dialogue):
            span = (m.start(), m.end())
            if is_overlapped(span):
                continue
            price_val = m.group(1)
            add_point(price_val, span)

        # 依据位置排序，保证后续时序分析一致
        price_points.sort(key=lambda p: p['position'])
        return price_points

    def detect_bundle_total(self, dialogue: str) -> Optional[Dict[str, Any]]:
        """
        识别组合总价表达，支持跨行识别
        例："牛奶和面包一共10元" / "牛奶+面包都算10" / "这两样打包10" / "两样一共10"
        跨行例："面包和饮料一起多少钱？" + "一起的话，一共8块5。" → 面包和饮料8.5元
        返回: { 'products': [p1, p2, ...], 'price': '10' }
        """
        try:
            cleaned_dialogue = self.clean_transcript_format(dialogue)
            lines = [l.strip() for l in cleaned_dialogue.split('\n') if l.strip()]
            if not lines:
                return None

            # 关键词集合
            total_keywords = [
                '一共', '总共', '合计', '总价', '算你', '都算', '打包', '套餐', '一起', '合起来', '合算', '合在一起',
                '三样', '两样', '几样', '这几样', '那几样', '全部', '全都', '所有'
            ]
            
            # 组合关键词（用于跨行匹配）
            bundle_keywords = [
                '一起', '打包', '套餐', '合起来', '合算', '合在一起', '都算', '算你',
                '三样', '两样', '几样', '这几样', '那几样', '全部', '全都', '所有'
            ]
            
            # 数量词模式（用于识别"三样"、"两样"等）
            quantity_patterns = [
                r'[两三四五六七八九十]\s*样',
                r'几\s*样',
                r'这\s*几\s*样',
                r'那\s*几\s*样',
                r'全部',
                r'全都',
                r'所有'
            ]

            # 为了稳定，从长到短匹配商品名
            product_names = sorted(self.product_prices.keys(), key=len, reverse=True)
            
            # 通用商品词汇映射（如"饮料"可能是"可乐"、"牛奶"等的统称）
            generic_product_map = {
                '饮料': ['可乐', '牛奶'],  # 饮料可能是可乐或牛奶
                '饮品': ['可乐', '牛奶'],
                '喝的': ['可乐', '牛奶'],
            }

            bundle_candidates: List[Dict[str, Any]] = []
            
            # 辅助函数：从对话开始到指定行收集所有提到的商品
            def collect_products_up_to_line(target_line_idx: int) -> List[str]:
                """从对话开始到target_line_idx行收集所有提到的商品（按出现顺序）"""
                all_mentioned_products: List[str] = []
                seen_products = set()
                for i in range(target_line_idx + 1):
                    line = lines[i]
                    for name in product_names:
                        if name and name in line and name not in seen_products:
                            all_mentioned_products.append(name)
                            seen_products.add(name)
                return all_mentioned_products
            
            # 方法1：单行检测（原有逻辑+数量词支持）
            for idx, line in enumerate(lines):
                # 收集该行命中的商品（去重保持顺序）
                hit_products: List[str] = []
                for name in product_names:
                    if name and name in line:
                        if name not in hit_products:
                            hit_products.append(name)
                
                # 处理通用商品词汇
                for generic, possible_products in generic_product_map.items():
                    if generic in line:
                        # 如果通用词汇在行中，尝试匹配可能的商品
                        # 优先匹配已经在行中出现的商品
                        for prod in possible_products:
                            if prod not in hit_products and prod in product_names:
                                # 如果通用词汇附近有其他商品，可能是组合
                                hit_products.append(prod)
                                break
                
                # 兼容 “+” 连接的多商品语法（如 牛奶+面包）
                if '+' in line and len(hit_products) < 2:
                    # 基于 + 进行拆分后再匹配
                    for part in line.split('+'):
                        for name in product_names:
                            if name and name in part and name not in hit_products:
                                hit_products.append(name)
                        # 也检查通用词汇
                        for generic, possible_products in generic_product_map.items():
                            if generic in part:
                                for prod in possible_products:
                                    if prod not in hit_products and prod in product_names:
                                        hit_products.append(prod)
                                        break

                # 检查是否有数量词+价格（如"三样13块"）
                has_quantity_word = any(re.search(pattern, line) for pattern in quantity_patterns)
                
                if has_quantity_word:
                    # 如果有数量词，从对话开始收集所有提到的商品
                    # 分析整个对话中与组合相关的价格点，优先选择最后确认的成交价
                    all_points = self.extract_all_price_points('\n'.join(lines[:idx+1]))
                    # 从对话开始收集所有商品
                    all_products = collect_products_up_to_line(idx)
                    if len(all_products) >= 2 and all_points:
                        # 优先选择类型为'final'（成交价）的价格点
                        final_prices = [p for p in all_points if p['type'] == 'final']
                        if final_prices:
                            # 选择最后一个成交价
                            best_price_point = max(final_prices, key=lambda x: x['position'])
                            price = best_price_point['price']
                        else:
                            # 如果没有成交价，选择最后一个价格
                            price = all_points[-1]['price']
                        
                        # 检查是否有确认词（如"好"、"成交"等），提高优先级
                        confirmation_keywords = ['好', '成交', '可以', '行', '同意', '定了', '确定']
                        has_confirmation = any(kw in line for kw in confirmation_keywords)
                        logger.debug(f"[组合总价] 数量词命中: line_idx={idx} products={all_products} price={price} 确认={has_confirmation} | line={line}")
                        bundle_candidates.append({ 
                            'products': all_products, 
                            'price': price, 
                            'line_idx': idx,
                            'has_confirmation': has_confirmation  # 标记是否有确认词
                        })
                
                if len(hit_products) >= 2 and any(k in line for k in total_keywords):
                    # 分析整个对话中与组合相关的价格点，优先选择最后确认的成交价
                    all_points = self.extract_all_price_points('\n'.join(lines[:idx+1]))
                    if all_points:
                        # 优先选择类型为'final'（成交价）的价格点
                        final_prices = [p for p in all_points if p['type'] == 'final']
                        if final_prices:
                            # 选择最后一个成交价
                            best_price_point = max(final_prices, key=lambda x: x['position'])
                            price = best_price_point['price']
                        else:
                            # 如果没有成交价，选择该行最后一个价格
                            line_points = self.extract_all_price_points(line)
                            if line_points:
                                price = line_points[-1]['price']
                            else:
                                price = all_points[-1]['price']
                        
                        # 检查是否有确认词
                        confirmation_keywords = ['好', '成交', '可以', '行', '同意', '定了', '确定']
                        has_confirmation = any(kw in line for kw in confirmation_keywords)
                        logger.debug(f"[组合总价] 单行命中: line_idx={idx} products={hit_products} price={price} 确认={has_confirmation} | line={line}")
                        bundle_candidates.append({ 
                            'products': hit_products, 
                            'price': price, 
                            'line_idx': idx,
                            'has_confirmation': has_confirmation
                        })

            # 方法2：跨行检测（新增+数量词支持）
            # 如果第一行提到多个商品+组合关键词，后续行提到价格+总价关键词，识别为组合总价
            for idx in range(len(lines) - 1):
                line1 = lines[idx]
                line2 = lines[idx + 1]
                
                # 检查第二行是否有数量词
                has_quantity_word_line2 = any(re.search(pattern, line2) for pattern in quantity_patterns)
                if has_quantity_word_line2:
                    # 如果第二行有数量词+价格，从对话开始收集所有商品
                    has_total_keyword_line2 = any(k in line2 for k in total_keywords)
                    if has_total_keyword_line2 or has_quantity_word_line2:
                        # 分析整个对话中与组合相关的价格点，优先选择最后确认的成交价
                        all_points = self.extract_all_price_points('\n'.join(lines[:idx+2]))
                        if all_points:
                            all_products = collect_products_up_to_line(idx + 1)
                            if len(all_products) >= 2:
                                # 优先选择类型为'final'（成交价）的价格点
                                final_prices = [p for p in all_points if p['type'] == 'final']
                                if final_prices:
                                    # 选择最后一个成交价
                                    best_price_point = max(final_prices, key=lambda x: x['position'])
                                    price = best_price_point['price']
                                else:
                                    # 如果没有成交价，选择最后一个价格
                                    price = all_points[-1]['price']
                                
                                # 检查是否有确认词
                                confirmation_keywords = ['好', '成交', '可以', '行', '同意', '定了', '确定']
                                has_confirmation = any(kw in line2 for kw in confirmation_keywords)
                                logger.debug(f"[组合总价] 跨行数量词命中: line1_idx={idx} line2_idx={idx+1} products={all_products} price={price} 确认={has_confirmation} | line1={line1} | line2={line2}")
                                bundle_candidates.append({ 
                                    'products': all_products, 
                                    'price': price, 
                                    'line_idx': idx + 1,
                                    'has_confirmation': has_confirmation
                                })
                
                # 检查第一行是否包含多个商品和组合关键词
                hit_products_line1: List[str] = []
                original_names_line1: List[str] = []  # 保存原始商品名（包括通用词汇）
                
                # 首先匹配已知商品
                for name in product_names:
                    if name and name in line1:
                        if name not in hit_products_line1:
                            hit_products_line1.append(name)
                            original_names_line1.append(name)
                
                # 处理通用商品词汇（第一行）
                for generic, possible_products in generic_product_map.items():
                    if generic in line1:
                        # 检查是否已经有匹配的商品
                        found_match = False
                        for prod in possible_products:
                            if prod in hit_products_line1:
                                found_match = True
                                break
                        
                        # 如果没有匹配的商品，添加第一个可能的商品
                        if not found_match:
                            for prod in possible_products:
                                if prod in product_names:
                                    hit_products_line1.append(prod)
                                    # 使用通用词汇作为原始名称
                                    original_names_line1.append(generic)
                                    break
                
                # 检查第一行是否有组合关键词
                has_bundle_keyword_line1 = any(k in line1 for k in bundle_keywords)
                
                # 检查第二行是否有总价关键词和价格
                has_total_keyword_line2 = any(k in line2 for k in total_keywords)
                points_line2 = self.extract_all_price_points(line2)
                
                # 如果第一行有多个商品+组合关键词，第二行有价格+总价关键词
                if len(hit_products_line1) >= 2 and has_bundle_keyword_line1 and has_total_keyword_line2 and points_line2:
                    # 分析整个对话中与组合相关的价格点，优先选择最后确认的成交价
                    all_points = self.extract_all_price_points('\n'.join(lines[:idx+2]))
                    if all_points:
                        # 优先选择类型为'final'（成交价）的价格点
                        final_prices = [p for p in all_points if p['type'] == 'final']
                        if final_prices:
                            # 选择最后一个成交价
                            best_price_point = max(final_prices, key=lambda x: x['position'])
                            price = best_price_point['price']
                        else:
                            # 如果没有成交价，选择第二行最后一个价格
                            price = points_line2[-1]['price']
                        
                        # 检查是否有确认词
                        confirmation_keywords = ['好', '成交', '可以', '行', '同意', '定了', '确定']
                        has_confirmation = any(kw in line2 for kw in confirmation_keywords)
                        logger.debug(f"[组合总价] 跨行命中: line1_idx={idx} line2_idx={idx+1} products={hit_products_line1} price={price} 确认={has_confirmation} | line1={line1} | line2={line2}")
                        candidate = { 
                            'products': hit_products_line1, 
                            'price': price, 
                            'line_idx': idx + 1,
                            'has_confirmation': has_confirmation
                        }
                        # 如果有原始名称（包含通用词汇），保存原始名称
                        if original_names_line1 and len(original_names_line1) == len(hit_products_line1):
                            candidate['original_names'] = original_names_line1
                        bundle_candidates.append(candidate)
            
            # 若存在多个组合价，优先选择有确认词的，否则选择最后出现的一条（以"最终确认"为准）
            if bundle_candidates:
                # 优先选择有确认词的候选
                confirmed_candidates = [c for c in bundle_candidates if c.get('has_confirmation', False)]
                if confirmed_candidates:
                    # 如果有确认词的，选择最后一个
                    best = max(confirmed_candidates, key=lambda x: x['line_idx'])
                    logger.debug(f"[组合总价] 最终选择(有确认词): products={best['products']} price={best['price']}")
                else:
                    # 否则选择最后出现的
                    best = max(bundle_candidates, key=lambda x: x['line_idx'])
                    logger.debug(f"[组合总价] 最终选择(最后出现): products={best['products']} price={best['price']}")
                
                result = { 'products': best['products'], 'price': best['price'] }
                # 如果有原始名称，添加到结果中
                if 'original_names' in best:
                    result['original_names'] = best['original_names']
                return result
            return None
        except Exception as e:
            logger.error(f"检测组合总价出错: {e}")
            return None

    # 清理对话转录格式，移除时间戳和说话人标识
    def clean_transcript_format(self, dialogue: str) -> str:
        """
        清理对话转录格式，移除时间戳和说话人标识
        处理格式如：0:00 - 0:01 [SPEAKER_1] 说慢点。
        """
        try:
            lines = dialogue.split('\n')
            cleaned_lines = []
            logger.debug(f"[清理] 原始行数: {len(lines)}")
            
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                
                # 匹配时间戳格式：0:00 - 0:01 [SPEAKER_X] 内容
                # 或者：0:00 - 0:01 [SPEAKER_X]内容
                timestamp_pattern = r'^\d+:\d+\s*-\s*\d+:\d+\s*\[SPEAKER_\d+\]\s*'
                match = re.match(timestamp_pattern, line)
                
                if match:
                    # 提取说话人标识后的内容
                    content = line[match.end():].strip()
                    if content:
                        cleaned_lines.append(content)
                        logger.debug(f"[清理] 去除时间戳行 → {content}")
                else:
                    # 如果没有匹配到时间戳格式，保留原行
                    cleaned_lines.append(line)
            
            logger.debug(f"[清理] 清理后行数: {len(cleaned_lines)}")
            return '\n'.join(cleaned_lines)
            
        except Exception as e:
            logger.error(f"清理转录格式时出错: {e}")
            return dialogue  # 如果出错，返回原始对话

    # 分类价格类型
    def classify_price_type(self, context: str, price: str) -> str:
        """分类价格类型"""
        context_lower = context.lower()
        
        # 成交相关关键词
        if any(word in context_lower for word in [
            '成交', '同意', '行吧', '好吧', '可以', '那就', '算了', '成义价', '成义', '诚意价', '诚意', 
            '最终价', '最终价格', '成交价', '就这个价格', '同意价格', '就按你说的', '就这样吧', 
            '算了吧', '那就这样', '成交了', '定了', '确定', '敲定', '就这么定了', '一言为定',
            '成交吧', '可以了', '行', '好', '成', '定', '敲', '拿走吧', '拿去吧', '成交价格',
            '最终成交', '最后价格', '成交金额', '成交价', '实价', '真价', '一口价', '最低价',
            '特价', '优惠价', '打折价', '促销价', '活动价', '会员价', '批发价', '成本价',
            '亏本价', '友情价', '内部价', '员工价', '熟人价', '老客户价', '回头客价',
            '拿去拿去', '拿去', '交个朋友', '纯粹是交个朋友', '没什么利润了', '看你这么喜欢',
            '立马扫码', '扫给你', '扫码', '扫', '付款', '支付', '转账'
        ]):
            return 'final'
        
        # 还价相关关键词
        if any(word in context_lower for word in [
            '便宜点', '太贵', '怎么样', '行不行', '砍价', '还价', '降价', '打折', '优惠', 
            '便宜', '便宜些', '便宜一些', '便宜一点', '便宜些吧', '便宜点吧', '便宜一点吧',
            '太贵了', '贵了', '贵', '价格高', '价高', '能不能便宜', '能便宜点吗', '能便宜些吗',
            '便宜多少', '便宜几块', '便宜几元', '便宜点行吗', '便宜点可以吗', '便宜点好吗',
            '砍价', '还价', '讲价', '议价', '讨价还价', '商量价格', '商量价钱', '谈价格',
            '谈价钱', '价格商量', '价钱商量', '价格谈判', '价钱谈判', '价格协商', '价钱协商',
            '能不能少', '能少点吗', '能少些吗', '少点', '少些', '少一点', '少一些',
            '打个折', '给个折扣', '给个优惠', '给个特价', '给个活动价', '给个会员价',
            '老客户', '回头客', '熟人', '朋友', '交个朋友', '图个吉利', '开个张', '冲个量',
            '各退一步', '退一步', '让步', '妥协', '折中', '中间价', '折中价', '平衡价',
            '再商量', '再谈谈', '再考虑', '再想想', '再议', '再协商'
        ]):
            return 'counter_offer'
        
        # 报价相关关键词
        if any(word in context_lower for word in [
            '原价', '给你', '卖你', '价格', '多少钱', '售价', '标价', '定价', '报价', '要价',
            '卖价', '零售价', '市场价', '正常价', '标准价', '官方价', '指导价', '建议价',
            '多少钱', '什么价', '什么价钱', '价格多少', '价钱多少', '卖多少', '要多少',
            '收多少', '多少元', '多少块', '多少人民币', '多少rmb', '多少￥', '多少¥',
            '给你', '卖你', '卖给你', '给你', '给你', '卖给你', '卖给你', '卖给你',
            '原价', '原价是', '原价要', '原价卖', '原价多少', '原价多少钱', '原价什么价',
            '标价', '标价是', '标价要', '标价卖', '标价多少', '标价多少钱', '标价什么价',
            '定价', '定价是', '定价要', '定价卖', '定价多少', '定价多少钱', '定价什么价',
            '售价', '售价是', '售价要', '售价卖', '售价多少', '售价多少钱', '售价什么价',
            '成本', '成本价', '成本是', '成本要', '成本多少', '成本多少钱', '成本什么价',
            '进价', '进价是', '进价要', '进价多少', '进价多少钱', '进价什么价',
            '批发价', '批发价是', '批发价要', '批发价多少', '批发价多少钱', '批发价什么价'
        ]):
            return 'offer'
        
        return 'unknown'

    # 确定最终价格
    def determine_final_price(self, price_points: List[Dict[str, Any]], dialogue: str) -> Dict[str, str]:
        """确定最终价格"""
        # 1. 优先查找明确的成交价格
        final_prices = [p for p in price_points if p['type'] == 'final']
        logger.debug(f"[判定] 成交型价格点数量: {len(final_prices)}")
        if final_prices:
            # 取最后一个成交价格
            latest_final = max(final_prices, key=lambda x: x['position'])
            logger.debug(f"[判定] 采用最后成交价: {latest_final['price']} | 上下文: {latest_final['context'].strip()}")
            return {
                'price': latest_final['price'],
                'reason': f"明确成交价格: {latest_final['context'].strip()}"
            }
        
        # 2. 查找总价计算相关价格
        total_price = self.find_total_price(dialogue)
        if total_price:
            logger.debug(f"[判定] 匹配到总价表达: {total_price}")
            return {
                'price': total_price,
                'reason': f"总价计算: {total_price}元"
            }
        
        # 3. 分析价格变化趋势
        if len(price_points) >= 2:
            # 按位置排序
            sorted_prices = sorted(price_points, key=lambda x: x['position'])
            
            # 查找最后几个价格点
            last_prices = sorted_prices[-3:]  # 取最后3个价格点
            logger.debug(f"[判定] 最后价格点: {[p['price'] for p in last_prices]}")
            
            # 如果最后几个价格中有还价，取最后一个
            counter_offers = [p for p in last_prices if p['type'] == 'counter_offer']
            if counter_offers:
                final_price = max(counter_offers, key=lambda x: x['position'])
                logger.debug(f"[判定] 采用最后还价: {final_price['price']} | 上下文: {final_price['context'].strip()}")
                return {
                    'price': final_price['price'],
                    'reason': f"最后还价: {final_price['context'].strip()}"
                }
            
            # 否则取最后一个价格
            final_price = sorted_prices[-1]
            logger.debug(f"[判定] 采用最后提及价格: {final_price['price']} | 上下文: {final_price['context'].strip()}")
            return {
                'price': final_price['price'],
                'reason': f"最后提及价格: {final_price['context'].strip()}"
            }
        
        # 4. 只有一个价格点
        if price_points:
            return {
                'price': price_points[0]['price'],
                'reason': f"唯一价格: {price_points[0]['context'].strip()}"
            }
        
        return {'price': '0', 'reason': '未找到价格'}

    def find_total_price(self, dialogue: str) -> Optional[str]:
        """查找总价计算相关价格"""
        try:
            # 清理对话内容
            cleaned_dialogue = self.clean_transcript_format(dialogue)
            
            # 查找总价计算模式
            total_patterns = [
                # 抹零头模式（最高优先级）
                r'抹个零头[，,]?\s*(\d+(?:\.\d+)?)\s*元',
                r'抹零[，,]?\s*(\d+(?:\.\d+)?)\s*元',
                r'凑整[，,]?\s*(\d+(?:\.\d+)?)\s*元',
                r'整数[，,]?\s*(\d+(?:\.\d+)?)\s*元',
                r'(\d+(?:\.\d+)?)\s*元整',
                
                # 总价模式
                r'总共[是]?\s*(\d+(?:\.\d+)?)\s*元',
                r'一共[是]?\s*(\d+(?:\.\d+)?)\s*元',
                r'合计[是]?\s*(\d+(?:\.\d+)?)\s*元',
                r'总计[是]?\s*(\d+(?:\.\d+)?)\s*元',
                r'总价[是]?\s*(\d+(?:\.\d+)?)\s*元',
                
                # 最终价格模式
                r'最终[价格]?\s*(\d+(?:\.\d+)?)\s*元',
                r'最后[价格]?\s*(\d+(?:\.\d+)?)\s*元',
                r'成交价[格]?\s*(\d+(?:\.\d+)?)\s*元',
                
                # 计算结果显示
                r'加起来[是]?\s*(\d+(?:\.\d+)?)\s*元',
                r'等于\s*(\d+(?:\.\d+)?)\s*元',
                r'=\s*(\d+(?:\.\d+)?)\s*元'
            ]
            
            # 按优先级尝试匹配
            for pattern in total_patterns:
                match = re.search(pattern, cleaned_dialogue, re.IGNORECASE)
                if match:
                    logger.debug(f"[总价] 命中表达式: {pattern} → {match.group(1)}")
                    return match.group(1)
            
            return None
            
        except Exception as e:
            logger.error(f"查找总价时出错: {e}")
            return None

    # 计算置信度
    def calculate_confidence(self, final_price: Dict[str, str], price_points: List[Dict[str, Any]], dialogue: str) -> float:
        """计算置信度"""
        confidence = 0.0
        
        # 基础置信度
        if final_price['price'] != '0':
            confidence += 0.3
            logger.debug("[置信] 基础分 +0.3 (非零价格)")
        
        # 价格类型加分
        final_price_obj = next((p for p in price_points if p['price'] == final_price['price']), None)
        if final_price_obj:
            if final_price_obj['type'] == 'final':
                confidence += 0.4  # 明确成交价格
                logger.debug("[置信] 类型分 +0.4 (final)")
            elif final_price_obj['type'] == 'counter_offer':
                confidence += 0.3  # 还价
                logger.debug("[置信] 类型分 +0.3 (counter_offer)")
            elif final_price_obj['type'] == 'offer':
                confidence += 0.2  # 报价
                logger.debug("[置信] 类型分 +0.2 (offer)")
        
        # 位置加分（越靠后越可能是最终价格）
        if final_price_obj:
            total_length = len(dialogue)
            position_ratio = final_price_obj['position'] / total_length
            confidence += position_ratio * 0.2
            logger.debug(f"[置信] 位置分 +{position_ratio * 0.2:.3f} (ratio={position_ratio:.3f})")
        
        # 上下文关键词加分
        context = final_price_obj['context'] if final_price_obj else ''
        if any(word in context for word in ['成交', '同意', '行', '好', '可以']):
            confidence += 0.1
            logger.debug("[置信] 关键词分 +0.1 (成交信号)")
        
        return min(confidence, 1.0)  # 确保不超过1.0

    # 格式化价格，添加单位
    def format_price_with_unit(self, price: str, dialogue: str) -> str:
        """
        格式化价格，添加单位
        如果价格本身没有单位，默认使用"元"
        """
        try:
            # 清理价格字符串，去掉引号等
            price = str(price).strip().strip('"').strip("'")
            
            # 检查价格本身是否已经包含单位
            if any(unit in price for unit in ['元', 'RMB', '￥', '块', '块钱']):
                # 如果价格本身有单位，直接返回
                logger.debug(f"[格式] 保留原单位: {price}")
                return price
            else:
                # 如果价格本身没有单位，添加默认单位"元"
                logger.debug(f"[格式] 添加默认单位: {price} → {price}元")
                return f"{price}元"
        except Exception as e:
            logger.error(f"格式化价格时出错: {e}")
            return f"{price}元"
    
    # 智能模型选择策略
    def select_model_strategy(self, dialogue: str) -> str:
        """
        根据对话复杂度智能选择模型
        返回: "ollama" 或 "zhipu"
        """
        try:
            dialogue_length = len(dialogue)
            lines_count = len([l for l in dialogue.split('\n') if l.strip()])
            
            # 复杂度评估指标
            has_multiple_products = len([p for p in self.product_prices.keys() if p in dialogue]) >= 2
            has_complex_pricing = any(kw in dialogue for kw in ['一共', '总共', '打包', '组合', '+'])
            has_multiple_rounds = dialogue.count('老板') >= 3 or dialogue.count('顾客') >= 3
            
            # 复杂度评分
            complexity_score = 0
            if dialogue_length > 1000:
                complexity_score += 2
            elif dialogue_length > 500:
                complexity_score += 1
            
            if lines_count > 15:
                complexity_score += 2
            elif lines_count > 10:
                complexity_score += 1
            
            if has_multiple_products:
                complexity_score += 2
            
            if has_complex_pricing:
                complexity_score += 2
            
            if has_multiple_rounds:
                complexity_score += 1
            
            # 决策逻辑
            # 复杂度 <= 3: 使用本地模型（快速、免费）
            # 复杂度 > 3: 使用云端模型（准确度更高）
            if complexity_score <= 3:
                logger.info(f"📊 对话复杂度评分: {complexity_score}，选择本地模型（快速）")
                return "ollama"
            else:
                logger.info(f"📊 对话复杂度评分: {complexity_score}，选择云端模型（高准确度）")
                return "zhipu"
                
        except Exception as e:
            logger.warning(f"模型选择策略评估失败，默认使用本地模型: {e}")
            return "ollama"
    
    # 调用大模型进行价格分析（智能选择策略）
    def invoke_negotiation_model(self, dialogue: str) -> str:
        """
        调用大模型进行价格分析
        支持智能选择：根据对话复杂度自动选择本地或云端模型
        """
        try:
            # 智能选择模型
            strategy = self.select_model_strategy(dialogue)
            
            if strategy == "ollama":
                try:
                    return self.invoke_ollama_model(dialogue)
                except Exception as e:
                    logger.warning(f"Ollama调用失败，降级到智谱AI: {e}")
                    return self.invoke_zhipu_model(dialogue)
            else:  # zhipu
                try:
                    return self.invoke_zhipu_model(dialogue)
                except Exception as e:
                    logger.warning(f"智谱AI调用失败，降级到Ollama: {e}")
                    return self.invoke_ollama_model(dialogue)
                    
        except Exception as e:
            logger.error(f"所有模型调用失败: {e}")
            return "0"
    
    # 生成优化的Prompt指令
    def build_optimized_prompt(self, dialogue: str) -> str:
        """
        构建优化的Prompt，包含few-shot示例和清晰的规则说明
        """
        instruction = """你是一名资深的零售店老板助理，擅长从砍价对话中准确提取最终成交价格。

任务：从以下对话中识别最终成交价格（单位：元）。

核心规则：
1. 如果对话涉及多个商品（如"牛奶和面包"），优先识别组合总价表达（如"一共10元"、"都算10"）
2. 如果对话中多次提到价格，选择最后确认或最终成交的价格
3. 价格可能是整数或小数（如4.5、10.8），必须保留小数点
4. 只输出阿拉伯数字，不要包含单位、文字或标点符号

示例：
示例1 - 单个商品简单对话：
顾客："老板，这面包多少钱？"
老板："5块。"
顾客："便宜点，4块5行不？"
老板："行，老顾客就给你4块5。"
→ 输出：4.5

示例2 - 多商品组合总价：
顾客："牛奶和面包一起拿，抹个零头？"
老板："行，牛奶和面包一共10元。"
→ 输出：10

示例3 - 多次还价，取最终确认：
顾客："总价9行不？"
老板："9有点低，算你10吧。"
顾客："行，那就10。"
→ 输出：10

示例4 - 复杂对话，最后确认：
顾客："三样一共多少？"
老板："牛奶+面包+牛肉干……那算你25吧。"
顾客："那牛肉干下次吧，还是按刚说的牛奶面包多少钱？"
老板："行，牛奶和面包一共10元。"
→ 输出：10（注意：这是最后确认的牛奶和面包的组合总价，不是25）

请分析以下对话并只输出最终成交价格（阿拉伯数字）：
"""
        return instruction + f"\n{dialogue}"
    
    # 调用Ollama本地模型
    def invoke_ollama_model(self, dialogue: str) -> str:
        """调用Ollama本地模型"""
        logger.info("🤖 调用Ollama本地模型进行分析...")
        
        instruction = self.build_optimized_prompt(dialogue)
        
        # 构建请求数据
        request_data = {
            "model": self.config.OLLAMA_MODEL,
            "prompt": instruction,
            "stream": False,
            "options": {
                "temperature": 0.1,  # 低温度提高输出稳定性和确定性
                "top_p": 0.9,  # 核采样，平衡多样性和准确性
                "num_predict": 50  # 限制输出长度（只需要数字）
            }
        }
        
        # 发送请求
        response = requests.post(
            self.config.OLLAMA_API_URL,
            json=request_data,
            timeout=120
        )
        
        if response.status_code == 200:
            result = response.json()
            # 格式化并显示详细响应信息
            self.format_ollama_response(result)
            response_text = result.get("response", "")
            return self.extract_pure_result(response_text)
        else:
            raise Exception(f"Ollama API调用失败: {response.status_code}")
    
    # 调用智谱AI模型
    def invoke_zhipu_model(self, dialogue: str) -> str:
        """调用智谱AI模型"""
        logger.info("🌐 调用智谱AI模型进行分析...")
        
        instruction = self.build_optimized_prompt(dialogue)
        
        # 构建请求数据
        request_data = {
            "model": self.config.ZHIPU_MODEL,  # 使用配置中的模型名称
            "messages": [
                {
                    "role": "user",
                    "content": instruction
                }
            ],
            "stream": False,
            "temperature": 0.1  # 低温度提高输出稳定性
        }
        
        headers = {
            "Authorization": f"Bearer {self.config.ZHIPU_API_KEY}",
            "Content-Type": "application/json"
        }
        
        # 发送请求
        response = requests.post(
            self.config.ZHIPU_API_URL,
            json=request_data,
            headers=headers,
            timeout=120
        )
        
        if response.status_code == 200:
            result = response.json()
            # 格式化并显示详细响应信息
            self.format_zhipu_response(result)
            content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            return self.extract_pure_result(content)
        else:
            raise Exception(f"智谱AI API调用失败: {response.status_code}")
    
    # 从模型返回的结果中提取纯文本内容，去除<think>标签及其内容
    def extract_pure_result(self, model_response: str) -> str:
        """
        从模型返回的结果中提取纯文本内容，去除<think>标签及其内容
        对应Java版本的extractPureResult方法
        """
        # 查找最后一个 </think> 标签的位置
        last_think_end_index = model_response.rfind("</think>")
        
        # 如果找到了 </think> 标签
        if last_think_end_index != -1:
            # 提取 </think> 标签之后的内容，并去除首尾空白
            return model_response[last_think_end_index + len("</think>"):].strip()
        
        # 如果没有找到 </think> 标签，返回原内容（去除首尾空白）
        return model_response.strip()
    
    # 格式化并显示Ollama API响应信息
    def format_ollama_response(self, response_data: dict):
        """
        格式化并显示Ollama API响应信息
        对应Java版本的formatResponse方法
        """
        try:
            model = response_data.get("model", "未知模型")
            response_text = response_data.get("response", "")
            done = response_data.get("done", False)
            done_reason = response_data.get("done_reason", "未知")
            total_duration = response_data.get("total_duration", 0)
            load_duration = response_data.get("load_duration", 0)
            prompt_eval_count = response_data.get("prompt_eval_count", 0)
            prompt_eval_duration = response_data.get("prompt_eval_duration", 0)
            eval_count = response_data.get("eval_count", 0)
            eval_duration = response_data.get("eval_duration", 0)
            
            print("\n" + "="*50)
            print("🤖 Ollama本地模型分析结果")
            print("="*50)
            print(f"模型: {model}")
            print(f"回答: {response_text}")
            print(f"完成状态: {'已完成' if done else '未完成'}")
            print(f"完成原因: {done_reason}")
            print(f"总耗时: {total_duration / 1_000_000_000.0:.3f} 秒")
            print(f"加载耗时: {load_duration / 1_000_000_000.0:.3f} 秒")
            print(f"提示词评估数: {prompt_eval_count}")
            print(f"提示词评估耗时: {prompt_eval_duration / 1_000_000_000.0:.3f} 秒")
            print(f"生成评估数: {eval_count}")
            print(f"生成评估耗时: {eval_duration / 1_000_000_000.0:.3f} 秒")
            print("="*50)
            
        except Exception as e:
            logger.error(f"格式化Ollama响应时出错: {e}")
    
    # 格式化并显示智谱AI API响应信息
    def format_zhipu_response(self, response_data: dict):
        """
        格式化并显示智谱AI API响应信息
        """
        try:
            model = response_data.get("model", "未知模型")
            choices = response_data.get("choices", [])
            usage = response_data.get("usage", {})
            
            if choices:
                message = choices[0].get("message", {})
                content = message.get("content", "")
                finish_reason = choices[0].get("finish_reason", "未知")
            else:
                content = "无响应内容"
                finish_reason = "未知"
            
            print("\n" + "="*50)
            print("🌐 智谱AI模型分析结果")
            print("="*50)
            print(f"模型: {model}")
            print(f"回答: {content}")
            print(f"完成原因: {finish_reason}")
            
            if usage:
                total_tokens = usage.get("total_tokens", 0)
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)
                print(f"总token数: {total_tokens}")
                print(f"提问token: {prompt_tokens}")
                print(f"回答token: {completion_tokens}")
            
            print("="*50)
            
        except Exception as e:
            logger.error(f"格式化智谱AI响应时出错: {e}")
